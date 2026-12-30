#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "google-api-python-client",
#   "google-auth-oauthlib",
#   "google-auth-httplib2",
# ]
# ///
"""md2gdoc: two-way sync between one or more markdown files and a native Google Doc.

This file is the whole tool. The text layer, `normalize()` and `push_form()`, follows docs/design.md "Script
design" with tests/fixtures/ as its evidence (PT-005). The commands `init`, `pull`, `push`, `sync` and `status`,
the state file and the merge follow the same section (PT-006, PT-007). The write path, `plan_edits` and `write_doc`,
edits the Doc in place where it can and replaces it where it cannot, carrying the comments over (PT-009, "Whole-document
replace" there). Several files share one Doc as a file group, `read_group` and `write_group` (PT-044, PD-003).
`auto` puts an unattended run on a schedule, a launchd agent on macOS (PT-051).
A state file of rules 2 is synced by PD-005's reading side, ported from its simulation: one reader of markdown
(`md_parse`, `units`), the carry of a Doc's change into the file's own lines (`carry_checked`) and the commands on
it (`sync_b`, `pull_b`, `push_cmd_b`), the merge of both sides' changes (`merge_b`) and the writer (`plan_b`,
`push_b`); one of rules 1, which every Doc made before release B has, is taken over to rules 2 by its first `sync`
or `push` that finds the Doc as its last sync left it, at once from the file as written (`TAKE_OVER`, `_at_once`),
else by release A's paths until one ends in sync on both sides (`_take_over`), where the run is given --replace or
`avoid_whole_replace` is false, and else refused (`_unasked`, PT-089); `init` makes rules 2.
What md2gdoc prints calls the take-over the upgrade, to md2gdoc 0.2.0's way of syncing (PT-087).
The Google client libraries are imported only on the auth path, so the text layer and the tests run
without them.
"""

from __future__ import annotations

import argparse
import bisect
import codecs
import collections
import copy
import datetime
import difflib
import functools
import hashlib
import html.entities
import itertools
import json
import math
import os
import plistlib
import re
import shlex
import string
import sys
import time
import unicodedata
import urllib.parse
from pathlib import Path
from typing import NamedTuple

# The one version string (PT-048): pyproject.toml reads it, `--version` prints it, a release sets it (README, Release).
__version__ = "0.2.1"

# A heading whose whole text the export wrapped in bold.
_HEADING_BOLD = re.compile(r"^(#{1,6} )\*\*((?:(?!\*\*).)+)\*\*[ \t]*$")
# Characters the export escapes in prose (`!`, `$` and `\` since fixture 14's math and alerts; `+`, `~` and `)` since
# fixture 16, PT-035: a literal `+` or `~` in prose, each tilde of a literal `~~~`, a `)` after digits before a space;
# `(` because the import consumes a `\(` the file holds). `\`` is left alone, since no push sends a raw fence. A
# deliberate escape of one of these in the file is dropped too, as fixture 07's `\_`, which can turn text into markup
# (`\***x***`, `\~\~x\~\~`).
_ESCAPE = re.compile(r"\\([-\[\]#_<>:*.!$\\+~()&])")
# What makes an `&` a character reference when it follows one: a name and `;`, or `#`, a number and `;` (CommonMark
# 2.5). The export escapes an `&` before a letter as `\&`, and a `#` as anywhere, so `&\#` (fixture 18, PT-054);
# where dropping that escape would make a reference, `&copy;` for the Doc's own text, it stays, written `\&`.
_REF = re.compile(r"(?:#(?:[0-9]{1,7}|[xX][0-9a-fA-F]{1,6})|([A-Za-z][A-Za-z0-9]*));")
_REF_HASH = re.compile(r"&\\#(?=(?:[0-9]{1,7}|[xX][0-9a-fA-F]{1,6});)")
# An escape that keeps a line from becoming a block, where the character would make one: a bullet or heading marker
# followed by a space or the end, a quote mark, an ordered marker of up to nine digits before a space, a rule or
# fence opener (`\---`, `\***`, `\___`, `\~~~`, which the export writes `\~\~\~`); `\+1` or `\#tag` is prose and is
# unescaped (fixture 16).
_BLOCK_ESCAPE = re.compile(r"^[ \t]*\\(?:[-*+](?=[ \t]|$)|-(?=-)|\*(?=\*)|_(?=_)|~(?=(?:\\?~){2})|#(?=#*(?:[ \t]|$))|>)"
                           r"|^[ \t]*\d{1,9}\\[.)](?=[ \t]|$)")
# A code span inside a line; what is inside it is left alone.
_SPAN = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")
# A link whose text is its own URL.
_AUTOLINK = re.compile(r"\[(https?://[^\]\s]+)\]\(\1\)")
# A table delimiter row, with or without alignment colons.
_DELIM_ROW = re.compile(r"^\|(?:[ \t]*:?-+:?[ \t]*\|)+[ \t]*$")
# A list item: bullet or ordered, with its indent.
_LIST_ITEM = re.compile(r"^([ \t]*)(?:[-*+]|\d+[.)])[ \t]+")
# A whole line that is one code span, with optional leading whitespace outside it.
_SPAN_LINE = re.compile(r"^([ \t]*)(`+)(.*)\2[ \t]*$")
# A fence line, backtick or tilde, at the left margin.
_FENCE = re.compile(r"^(```+|~~~+)(.*)$")
# Lines that start a block other than a paragraph, once their indent is removed.
_BLOCK_START = re.compile(r"^(?:#{1,6} |>|\||[-*+][ \t]|\d+[.)][ \t]|```|~~~|\[\^|---|\*\*\*|=+$)")
# Blockquote markers at the start of a line, as many as it has.
_QUOTE = re.compile(r"^(?:[ \t]*>[ \t]?)*")
# Lines that cannot take a hard break: blank, fence, heading, table, rule, or a code run's own line.
_NO_BREAK = re.compile(r"^(?:$|#{1,6} |\||```|~~~|---|\*\*\*|=+$)")


# The rules number (PT-057): raised by one whenever `normalize` gives another text for one it took before. The state
# file holds both sides as the rules of its last sync left them and says by which, `rules`; one with a lower
# number has both normalized again as it is read (`load_state`), since a line the old rules left other than today's
# reads as changed on a side nobody touched, and two such sides as a conflict. tests/test_normalize.py pins it.
RULES = 1
# The rules number of a state file under PD-005's rules (R2): it holds the file's body and the Doc's settled export
# as read, nothing computed, so no normalizer reads it and RULES does not apply to it. A state file of RULES or lower
# is synced by release A's paths, frozen, until it is taken over (`take_over`, R9).
RULES_B = 2
# Whether release B's rules are on (PD-005, R9): `init` makes a state of rules 2, and a `sync` or `push` takes a state
# of rules 1 over to rules 2, at once where the Doc reads as its snapshot (`_at_once`), else after release A's paths
# end at exit 0 with both sides in sync (`_take_over`):
# one announced whole replace of the Doc from the file as written, so that the carry then reads a Doc in the form it
# is proven on (tests/test_release_b.py, `TakeOverTurnedAround`). On since stage 3c of PT-066, after the live run's
# M6 took twelve Docs over (tests/roundtrip/live/item-M6.json). Off, every command is release A's, as the replays of
# tests/test_release_a.py and tests/test_roundtrip.py hold it byte for byte, with the switch off for their run.
# Messages call the take-over the upgrade, and rules 1 and 2 md2gdoc 0.1.0's and 0.2.0's way of syncing (PT-087).
TAKE_OVER = True


def normalize(text: str, src: str | None = None) -> str:
    """Undo the export's noise so a Doc's markdown compares to the file's.

    `src` is the local file, used only for what the Doc cannot hold: the fences' info strings.
    """
    lines = text.split("\n")
    lines = _fold_code_runs(lines, _info_strings(src) if src is not None else [])
    out: list[str] = []
    stack: list[int] = []  # indents of the open list levels, as the export wrote them
    for line, is_code in lines:
        if is_code:
            out.append(line)
            continue
        line = line.rstrip(" \t")
        if line == "":
            out.append(line)
            continue
        line = _HEADING_BOLD.sub(r"\1\2", line)
        if _DELIM_ROW.match(line):
            line = "|" + "".join(" --- |" for _ in line.strip("| \t").split("|"))
        line = _outside_spans(line, _unescape)
        item = _LIST_ITEM.match(line)
        if item:
            width = len(item.group(1).expandtabs(4))
            while stack and width < stack[-1]:
                stack.pop()
            if not stack or width > stack[-1]:
                stack.append(width)
            line = " " * (4 * (len(stack) - 1)) + line[len(item.group(1)):]
        elif not line.startswith((" ", "\t")):
            stack.clear()
        out.append(line)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n"


def push_form(text: str) -> str:
    """The markdown sent to Google in place of the file; never written back.

    Fenced blocks become code runs; soft line breaks in a paragraph become hard breaks, so the Doc keeps the
    file's lines; everything else passes through.
    """
    lines = text.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        fence = _FENCE.match(lines[i])
        if fence:
            close = _find_close(lines, i + 1, fence.group(1))
            if close is not None:
                out.extend(_code_run(lines[i + 1:close]))
                i = close + 1
                continue
        line = lines[i]
        inner, following = _quoted(line, lines[i + 1] if i + 1 < len(lines) else "")
        if _takes_break(inner) and _continues(following) and not (
            _span_line(inner) and (_span_line(following) or following.strip(" \t") == "")
        ):
            line = line.rstrip(" \t") + "  "
        out.append(line)
        i += 1
    return "\n".join(out)


def _quoted(line: str, following: str) -> tuple[str, str]:
    """Two lines inside the same blockquote markers, so a quote's lines take hard breaks as a paragraph's do (an
    alert's `[!NOTE]` line must stay its own line, fixture 14); lines quoted differently are themselves."""
    marks = [_QUOTE.match(x) for x in (line, following)]
    if marks[0].group(0).count(">") != marks[1].group(0).count(">"):
        return line, following
    return line[marks[0].end():], following[marks[1].end():]


def _find_close(lines: list[str], start: int, opener: str) -> int | None:
    for j in range(start, len(lines)):
        m = _FENCE.match(lines[j])
        if m and m.group(1)[0] == opener[0] and len(m.group(1)) >= len(opener) and m.group(2).strip() == "":
            return j
    return None


def _code_run(code: list[str]) -> list[str]:
    run: list[str] = []
    for line in code:
        stripped = line.lstrip(" \t")
        if stripped == "":
            run.append("&nbsp;")
            continue
        indent = line[: len(line) - len(stripped)].replace(" ", "&nbsp;").replace("\t", "&#9;")
        ticks = "`" * (max((len(m) for m in re.findall(r"`+", stripped)), default=0) + 1)
        if stripped.startswith("`") or stripped.endswith("`"):
            stripped = f" {stripped} "
        run.append(f"{indent}{ticks}{stripped}{ticks}")
    if len(run) == 1:
        run.append("&nbsp;")
    return [line + "  " for line in run[:-1]] + run[-1:]


def _takes_break(line: str) -> bool:
    """A paragraph line, list item, or continuation line: text the Doc would otherwise join with the next."""
    return not _NO_BREAK.match(line.lstrip(" \t"))


def _continues(line: str) -> bool:
    """A line that markdown would join onto the previous one as the same paragraph or item."""
    text = line.lstrip(" \t")
    return text != "" and not _BLOCK_START.match(text)


def _outside_spans(line: str, rewrite) -> str:
    """Apply `rewrite` to the parts of a line that are not inside a code span."""
    out: list[str] = []
    pos = 0
    for m in _SPAN.finditer(line):
        out.append(rewrite(line[pos:m.start()], pos == 0))
        out.append(m.group(0))
        pos = m.end()
    out.append(rewrite(line[pos:], pos == 0))
    return "".join(out)


def _unescape(text: str, at_line_start: bool = True) -> str:
    """Drop the export's escapes; one that keeps the line from becoming a block stays, so only at the line's start
    (after a code span the export escapes a dash too, PT-008's real run, and there it is prose)."""
    keep = _BLOCK_ESCAPE.match(text) if at_line_start else None
    head, tail = (text[: keep.end()], text[keep.end():]) if keep else ("", text)
    return head + _AUTOLINK.sub(r"\1", _ESCAPE.sub(_drop_escape, _REF_HASH.sub(r"\\&#", tail)))


def _drop_escape(m: re.Match) -> str:
    """The escaped character alone, but an `&` keeps its backslash where it would start a character reference."""
    if m.group(1) == "&":
        ref = _REF.match(m.string, m.end())
        if ref and (ref.group(1) is None or ref.group(1) + ";" in html.entities.html5):
            return m.group(0)
    return m.group(1)


def _info_strings(src: str) -> list[str]:
    infos: list[str] = []
    lines = src.split("\n")
    i = 0
    while i < len(lines):
        m = _FENCE.match(lines[i])
        if m:
            close = _find_close(lines, i + 1, m.group(1))
            if close is not None:
                infos.append(m.group(2).strip())
                i = close + 1
                continue
        i += 1
    return infos


def _span_line(line: str) -> tuple[str, str] | None:
    """(leading whitespace, span content) when the whole line is one code span, else None."""
    m = _SPAN_LINE.match(line)
    if not m:
        return None
    ticks, content = m.group(2), m.group(3)
    if re.search(rf"(?<!`)`{{{len(ticks)}}}(?!`)", content):
        return None
    if content.startswith(" ") and content.endswith(" ") and content.strip(" ") != "":
        content = content[1:-1]
    return m.group(1), content


def _fold_code_runs(lines: list[str], infos: list[str]) -> list[tuple[str, bool]]:
    """Turn each code run back into a fence, and keep a fence the text already has as it is.

    The second value marks code lines the other rules must skip.
    """
    runs: list[tuple[int, int]] = []  # (first, last) line indexes of each run
    fences: list[tuple[int, int]] = []  # (open, close) line indexes of each fence already in the text
    i = 0
    while i < len(lines):
        fence = _FENCE.match(lines[i])
        close = _find_close(lines, i + 1, fence.group(1)) if fence else None
        if close is not None:
            fences.append((i, close))
            i = close + 1
            continue
        if not _run_line(lines[i]) or not lines[i].endswith("  "):
            i += 1
            continue
        j = i
        while j + 1 < len(lines) and lines[j].endswith("  ") and _run_line(lines[j + 1]):
            j += 1
        if j > i and any(_span_line(line) for line in lines[i:j + 1]):
            runs.append((i, j))
        i = j + 1
    use_infos = infos if len(infos) == len(runs) else [""] * len(runs)
    regions = sorted([(first, last, info) for (first, last), info in zip(runs, use_infos)]
                     + [(first, last, None) for first, last in fences])
    out: list[tuple[str, bool]] = []
    pos = 0
    for first, last, info in regions:
        out.extend((line, False) for line in lines[pos:first])
        if info is None:
            out.extend((line, True) for line in lines[first:last + 1])
        else:
            body = []
            for line in lines[first:last + 1]:
                span = _span_line(line)
                body.append("" if span is None else span[0] + span[1])
            while body and body[-1] == "":
                body.pop()
            out.append(("```" + info, True))
            out.extend((line, True) for line in body)
            out.append(("```", True))
        pos = last + 1
    out.extend((line, False) for line in lines[pos:])
    return out


def _run_line(line: str) -> bool:
    """A line a code run may hold: one code span, or a blank code line (whitespace, never empty)."""
    return _span_line(line) is not None or (line != "" and line.strip(" \t") == "")


# The merge (sync): three-way on normalized lines, base = the snapshot, ours = the file, theirs = the Doc.

OURS, THEIRS = "api-edited", "hand-edited"  # the conflict-marker labels (language.md)
_MARKER = re.compile(r"^(<{7} " + OURS + r"|>{7} " + THEIRS + r")$")


def merge3(base: str, ours: str, theirs: str, answer: str | None = None) -> tuple[str, int]:
    """Merge two edits of `base`; returns the text and the number of conflicts, each marked in the text.

    Lines that match on all three sides are sync points; between two of them, a chunk changed on one side only
    takes that side, a chunk changed the same way on both takes it once, and a chunk changed differently on both
    is a conflict: both versions kept, `<<<<<<< api-edited` (the file) above, `>>>>>>> hand-edited` (the Doc)
    below. Where git would stop, two more rules keep a task list flowing, since neither loses a line: a chunk that
    kept its line count on both sides is merged line by line, so a box ticked on each of two neighbouring lines is no
    conflict; and lines one side added right before or after a chunk the other side changed are kept around the
    change, as are lines both sides added at the same place, the file's first. A line deleted on one side and edited
    on the other is a conflict, since the deletion is a change too. A chunk both sides changed to the same lines,
    but for how many blank lines stand where at least one stands on both, is the same change and takes the file's
    (PT-068): two blank lines against one is formatting. One against none is not, since a blank line ends a
    paragraph, and stays a conflict; so does any difference in a chunk that touches a fenced block.

    With `answer`, one of the two marker labels, a conflict is counted and not marked: the text holds that side's
    lines there alone, the file's for `api-edited`, the Doc's for `hand-edited` (`cmd_sync`, for `put_back`).
    """
    a, b, c = base.split("\n"), ours.split("\n"), theirs.split("\n")
    out: list[str] = []
    conflicts = 0
    ia = ib = ic = 0
    code_b, code_c = _fenced_lines(b), _fenced_lines(c)
    for ja, jb, jc, size in _sync_regions(a, b, c):
        y, z = b[ib:jb], c[ic:jc]
        x = a[ia:ja]
        same = (y != x and z != x and code_b.isdisjoint(range(ib, jb)) and code_c.isdisjoint(range(ic, jc))
                and _blanks_folded(y, b[ib - 1:ib], b[jb:jb + 1]) == _blanks_folded(z, c[ic - 1:ic], c[jc:jc + 1]))
        lines, n = (y, 0) if same else _merge_chunk(x, y, z, answer)
        out.extend(lines + a[ja:ja + size])
        conflicts += n
        ia, ib, ic = ja + size, jb + size, jc + size
    return "\n".join(out), conflicts


def _fenced_lines(lines: list[str]) -> set[int]:
    """The indexes of the lines of fenced blocks, the fence lines among them, for `merge3`, which reads more as
    fenced rather than less: a fence indented by any amount counts, as under a list item, and one never closed runs
    to the end. A fence closes on a line of its own character, at least as long, with nothing after it."""
    inside: set[int] = set()
    fence: str | None = None
    for i, line in enumerate(lines):
        m = _FENCE.match(line.lstrip(" \t"))
        if fence is not None or m:
            inside.add(i)
        if fence is None and m:
            fence = m.group(1)
        elif (fence is not None and m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence)
              and not m.group(2).strip()):
            fence = None
    return inside


def _blanks_folded(chunk: list[str], before: list[str], after: list[str]) -> list[str]:
    """`chunk` with each run of blank lines as one, and none at an end where the line next to the chunk is blank too:
    two texts equal this way differ only in how many blank lines stand where both have at least one."""
    out: list[str] = []
    last = before[0] if before else "x"
    for line in chunk:
        if line or last:
            out.append(line)
        last = line
    if out and not out[-1] and after and not after[0]:
        out.pop()
    return out


def _merge_chunk(x: list[str], y: list[str], z: list[str], answer: str | None = None) -> tuple[list[str], int]:
    """Merge one chunk between two sync points: base `x`, the file's `y`, the Doc's `z`; see `merge3`."""
    if y == x:
        return z, 0
    if z == x or y == z:
        return y, 0
    if not x:  # both sides added lines here: all kept, the file's first, what they share once
        p = next((i for i, (u, v) in enumerate(zip(y, z)) if u != v), min(len(y), len(z)))
        s = next((i for i, (u, v) in enumerate(zip(reversed(y[p:]), reversed(z[p:]))) if u != v),
                 min(len(y), len(z)) - p)
        return y + z[p:len(z) - s], 0
    if len(x) == len(y) == len(z) > 1:
        out: list[str] = []
        conflicts = 0
        for lines in zip(x, y, z):
            merged, n = _merge_chunk(*([line] for line in lines), answer)
            out.extend(merged)
            conflicts += n
        return out, conflicts
    for mine, other in ((y, z), (z, y)):  # one side added lines at an end of the chunk; the other changed it
        if len(mine) > len(x) and mine[:len(x)] == x:
            return other + mine[len(x):], 0
        if len(mine) > len(x) and mine[len(mine) - len(x):] == x:
            return mine[:len(mine) - len(x)] + other, 0
    if answer:
        return (y if answer == OURS else z), 1
    return [f"<<<<<<< {OURS}", *y, "=======", *z, f">>>>>>> {THEIRS}"], 1


def put_back(was: str, kept: str, target: str) -> str:
    """`target`, the file now, with each change from `was` to `kept` put in where it still holds what `was` held
    (PD-004). `was` is the file as a sync that marked a conflict read it, and `kept` what that sync's merge made of
    it, the file's own lines at each marked place: so the changes are the Doc's that merged without a conflict. A
    file that took them, with the markers answered, holds them already and comes back as it is, whatever was kept
    at a marked place; a file restored to what it was gets them again; and a chunk the file changed since is the
    file's, but for one that kept its line count, where each line the file still holds takes its change. Should
    the three texts not line up, so that a line would be written more often than either text holds it, nothing is
    put back."""
    if target == was:
        return kept
    a, b, c = was.split("\n"), target.split("\n"), kept.split("\n")
    out: list[str] = []
    ia = ib = ic = 0
    for ja, jb, jc, size in _sync_regions(a, b, c):
        x, y, z = a[ia:ja], b[ib:jb], c[ic:jc]
        if y == x:
            out.extend(z)
        elif len(x) == len(y) == len(z):
            out.extend(new if line == old else line for old, line, new in zip(x, y, z))
        else:
            out.extend(y)
        out.extend(a[ja:ja + size])
        ia, ib, ic = ja + size, jb + size, jc + size
    most = collections.Counter(b) | collections.Counter(c)
    if any(line and n > most[line] for line, n in collections.Counter(out).items()):
        return target
    return "\n".join(out)


def _without(base: str, new: str, gone: set[str]) -> str:
    """`new`, an edit of `base`, with each change that wrote a line of `gone` taken back."""
    a, c = base.split("\n"), new.split("\n")
    out: list[str] = []
    for tag, i1, i2, k1, k2 in difflib.SequenceMatcher(None, a, c, autojunk=False).get_opcodes():
        out.extend(a[i1:i2] if tag != "equal" and gone.intersection(c[k1:k2]) else c[k1:k2])
    return "\n".join(out)


def _sync_regions(a: list[str], b: list[str], c: list[str]) -> list[tuple[int, int, int, int]]:
    """(i, j, k, size): a[i:i+size] == b[j:j+size] == c[k:k+size], in order; the last one is empty, at the ends."""
    ab = difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    ac = difflib.SequenceMatcher(None, a, c, autojunk=False).get_matching_blocks()
    regions: list[tuple[int, int, int, int]] = []
    x = y = 0
    while x < len(ab) - 1 and y < len(ac) - 1:
        (i1, j1, n1), (i2, k2, n2) = ab[x], ac[y]
        lo, hi = max(i1, i2), min(i1 + n1, i2 + n2)
        if lo < hi:
            regions.append((lo, j1 + lo - i1, k2 + lo - i2, hi - lo))
        if i1 + n1 < i2 + n2:
            x += 1
        else:
            y += 1
    regions.append((len(a), len(b), len(c), 0))
    return regions


def marker_lines(text: str) -> int:
    return sum(1 for line in text.split("\n") if _MARKER.match(line))


def markers_left(text: str, state: dict) -> bool:
    """Whether the file holds marker lines nobody answered (PD-005, R7): more of them than the file a sync that
    marked a conflict read, which `pending` holds as `markers`, none when it holds no such key. Marker lines a file
    always held are its text (CB-511, TX-565). With no `pending` the count is held against the stored `local`, the
    file of the last sync: so a file marked by a release that wrote no `pending` is still refused, and so is a
    marker line typed into the file since, as before."""
    waits = pending(state)
    if waits:
        held = waits["markers"] if type(waits.get("markers")) is int else 0
    else:
        held = marker_lines(state["local"])
    return marker_lines(text) > held


# The two forms (PT-034). The file's form, `local` in the state file, is the normalized file: it keeps what Google's
# import drops (an HTML comment) and the file's own shape of a line the converter rewrites (a blank line before a
# list, a code span's trailing space). The Doc's form, `snapshot`, is the normalized export. A change made on one
# side is carried onto the other side's form by `replay`, so a Doc-only change leaves the file's form and a file-only
# change pushes nothing but the file's hunks; the two forms are never compared to each other.

_COMMENT_OPEN = re.compile(r"^ {0,3}<!--")
_RESOLVED_BOX = re.compile(r"^((?:    )*- )\[-\] ")


def _comment_lines(lines: list[str]) -> set[int]:
    """The indexes of the lines inside whole-line HTML comment blocks: a line starting with `<!--` (up to three spaces
    in), through the line holding `-->`; a comment that starts mid-line, one never closed, or one inside a fenced
    block is prose or code and stays."""
    skip: set[int] = set()
    fence: str | None = None
    i = 0
    while i < len(lines):
        m = _FENCE.match(lines[i])
        if fence is None and m and m.group(1)[0] in "`~":
            fence = m.group(1)
        elif fence is not None and m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
            fence = None
        elif fence is None and _COMMENT_OPEN.match(lines[i]):
            j = next((k for k in range(i, len(lines)) if "-->" in lines[k]), None)
            if j is not None:
                skip.update(range(i, j + 1))
                i = j + 1
                continue
        i += 1
    return skip


def doc_view(text: str) -> str:
    """The file's form as the Doc can hold it: the HTML comment blocks gone, as Google's import drops them, and the
    blank line that would double up with them; a file that opened with a comment opens with its first line."""
    lines = text.split("\n")
    skip = _comment_lines(lines)
    if not skip:
        return text
    out: list[str] = []
    for i, line in enumerate(lines):
        if i in skip:
            continue
        if line == "" and i - 1 in skip and (not out or out[-1] == ""):
            continue
        out.append(line)
    while len(out) > 1 and out[-1] == "" and out[-2] == "":
        out.pop()
    return "\n".join(out)


def _key(line: str) -> str:
    """What a line is for aligning the two forms: its text without the converter's rewrites of shape, a continuation
    line's indent and a resolved box shown open."""
    return _RESOLVED_BOX.sub(r"\1[ ] ", line.strip())


def replay(base: str, new: str, target: str) -> str:
    """The hunks of `base` to `new` carried onto `target`, the same text as `base` in the other form.

    The two forms are aligned line by line on `_key`, so a line the converter only reshaped (a continuation line it
    indented, a `[-]` it shows as `[ ]`) pairs with its other form, and the runs left unpaired are the lines one form
    alone has: the blank the converter puts before a list, an HTML comment. A hunk's edge inside such a run, or an
    insertion at its edge, takes the whole run, carrying the run's unchanged lines along in `new`'s form, so nothing
    is lost; a hunk that spans a comment of `target` keeps the comment, after the hunk's lines, between blank lines.
    """
    a, c, b = base.split("\n"), new.split("\n"), target.split("\n")
    comments = _comment_lines(b)
    keys_b = [object() if i in comments else _key(line) for i, line in enumerate(b)]
    blocks = difflib.SequenceMatcher(None, [_key(x) for x in a], keys_b, autojunk=False).get_matching_blocks()
    in_block = [False] * (len(a) + 1)
    for ai, _, n in blocks:
        for i in range(ai, ai + n):
            in_block[i] = True
    in_block[len(a)] = True

    def gap(i: int) -> tuple[int, int]:  # the unpaired run of `a` holding position i
        lo = hi = i
        while lo > 0 and not in_block[lo - 1]:
            lo -= 1
        while hi < len(a) and not in_block[hi]:
            hi += 1
        return lo, hi

    hunks: list[list[int]] = []
    for tag, i1, i2, k1, k2 in difflib.SequenceMatcher(None, a, c, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        if i1 == i2 and (not in_block[i1] or (i1 and not in_block[i1 - 1])):  # an insertion touching a run
            lo, hi = gap(i1 if not in_block[i1] else i1 - 1)
        else:
            lo = gap(i1)[0] if not in_block[i1] else i1
            hi = gap(i2 - 1)[1] if i2 > i1 and not in_block[i2 - 1] else i2
        k1, k2 = k1 - (i1 - lo), k2 + (hi - i2)
        if hunks and lo <= hunks[-1][1]:  # the widened hunk reaches the one before: one hunk
            hunks[-1][1], hunks[-1][3] = hi, k2
        else:
            hunks.append([lo, hi, k1, k2])

    def to_b(i: int, end: bool) -> int:
        """A position of `a` in `b`: inside a block, or at the edge of one; a start edge takes the block it opens, an
        end edge the block it closes, so a run only `b` has stays outside the hunk."""
        for ai, bj, n in blocks:
            if (ai < i <= ai + n) if end else (ai <= i < ai + n):
                return bj + i - ai
        for ai, bj, n in blocks:
            if ai <= i <= ai + n:
                return bj + i - ai
        return 0  # before the first block: the forms differ from their first line on, and the hunk opens `b`

    out: list[str] = []
    pos = 0
    for lo, hi, k1, k2 in hunks:
        j1, j2 = to_b(lo, False), to_b(hi, True)
        if hi == lo:
            j2 = j1
        j1 = max(j1, pos)
        j2 = max(j2, j1)
        out.extend(b[pos:j1])
        kept = [b[j] for j in range(j1, j2) if j in comments]
        out.extend(c[k1:k2])
        if kept:
            if out and out[-1] != "":
                out.append("")
            out.extend(kept)
            if j2 < len(b) and b[j2] != "":
                out.append("")
        pos = j2
    out.extend(b[pos:])
    return "\n".join(out)


# ---- The one reader of markdown (PD-005, R3). A port, into this one file (PD-002), of the parts of markdown-it-py
# 4.3.0 the reader reads with: CommonMark's block and inline rules, its tables and strikethrough, raw HTML on, no
# linkify and no typographer, as `MarkdownIt("commonmark").enable("table").enable("strikethrough")` gives, which the
# design's simulation reads with (tests/roundtrip/design/reader.py). The port keeps markdown-it's own rule names and
# order, so a reader of the two can hold them side by side; tests/test_release_b.py holds its token stream equal to
# the library's on every text of the round-trip record when the library is there. Its mdurl helpers (parse,
# encode, decode, format) and markdown-it-py's punycode helper are ported with it. Each is under the MIT License,
# whose notices follow as the installed packages give them (markdown-it-py 4.3.0's two LICENSE files, mdurl
# 0.1.2's LICENSE, the head of markdown-it-py's markdown_it/_punycode.py); a copy of this file keeps them.
#
# markdown-it-py (LICENSE):
#
# MIT License
#
# Copyright (c) 2020 ExecutableBookProject
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
#
# markdown-it, which markdown-it-py ports (LICENSE.markdown-it):
#
# Copyright (c) 2014 Vitaly Puzrin, Alex Kocharin.
#
# Permission is hereby granted, free of charge, to any person
# obtaining a copy of this software and associated documentation
# files (the "Software"), to deal in the Software without
# restriction, including without limitation the rights to use,
# copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the
# Software is furnished to do so, subject to the following
# conditions:
#
# The above copyright notice and this permission notice shall be
# included in all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
# EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES
# OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
# NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
# HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
# WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
# FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR
# OTHER DEALINGS IN THE SOFTWARE.
#
# mdurl (LICENSE):
#
# Copyright (c) 2015 Vitaly Puzrin, Alex Kocharin.
# Copyright (c) 2021 Taneli Hukkinen
#
# Permission is hereby granted, free of charge, to any person
# obtaining a copy of this software and associated documentation
# files (the "Software"), to deal in the Software without
# restriction, including without limitation the rights to use,
# copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the
# Software is furnished to do so, subject to the following
# conditions:
#
# The above copyright notice and this permission notice shall be
# included in all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
# EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES
# OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
# NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
# HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
# WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
# FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR
# OTHER DEALINGS IN THE SOFTWARE.
#
# --------------------------------------------------------------------------------
#
# .parse() is based on Joyent's node.js `url` code:
#
# Copyright Joyent, Inc. and other Node contributors. All rights reserved.
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to
# deal in the Software without restriction, including without limitation the
# rights to use, copy, modify, merge, publish, distribute, sublicense, and/or
# sell copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
# FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS
# IN THE SOFTWARE.
#
# punycode (markdown_it/_punycode.py):
#
# Copyright 2014 Mathias Bynens <https://mathiasbynens.be/>
# Copyright 2021 Taneli Hukkinen
#
# Permission is hereby granted, free of charge, to any person obtaining
# a copy of this software and associated documentation files (the
# "Software"), to deal in the Software without restriction, including
# without limitation the rights to use, copy, modify, merge, publish,
# distribute, sublicense, and/or sell copies of the Software, and to
# permit persons to whom the Software is furnished to do so, subject to
# the following conditions:
#
# The above copyright notice and this permission notice shall be
# included in all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
# EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
# MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
# NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
# LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
# OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
# WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

_MD_NESTING = 20  # the commonmark preset's maxNesting


class _MdToken:
    """One token of the parse, as markdown-it's Token, with only the fields the reader reads."""

    __slots__ = ("type", "tag", "nesting", "content", "info", "markup", "attrs", "map", "children", "level",
                 "lines")

    def __init__(self, kind: str, tag: str, nesting: int):
        self.type, self.tag, self.nesting = kind, tag, nesting
        self.content = self.info = self.markup = ""
        self.attrs: dict = {}
        self.map: list | None = None
        self.children: list | None = None
        self.level = 0
        self.lines = ""  # a code span's content with its line breaks, which markdown-it's `content` has as spaces

    def attrGet(self, name: str):  # noqa: N802 - markdown-it's name
        return self.attrs.get(name)


def _md_space(ch) -> bool:
    return ch == " " or ch == "\t"


_MD_WHITE = {0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0xA0, 0x1680, 0x202F, 0x205F, 0x3000}
_MD_TRIM = "".join(chr(c) for c in sorted(_MD_WHITE | set(range(0x2000, 0x200B)) | {0x2028, 0x2029}))
_MD_TRIM_RE = re.compile("[" + re.escape(_MD_TRIM) + "]+")
_MD_ASCII_PUNCT = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")


def _md_trim(text: str) -> str:
    return text.strip(_MD_TRIM)


def _md_white(code: int) -> bool:
    return 0x2000 <= code <= 0x200A or code in _MD_WHITE


def _md_punct(ch: str) -> bool:
    return ch in _MD_ASCII_PUNCT or unicodedata.category(ch).startswith(("P", "S"))


_MD_ENTITIES = {name.rstrip(";"): chars for name, chars in html.entities.html5.items()}
_MD_UNESCAPE = re.compile(r'\\([!"#$%&\'()*+,\-.\/:;<=>?@[\\\]^_`{|}~])|&([a-z#][a-z0-9]{1,31});', re.IGNORECASE)


def _md_code_ok(c: int) -> bool:
    return not (0xD800 <= c <= 0xDFFF or 0xFDD0 <= c <= 0xFDEF or (c & 0xFFFF) in (0xFFFF, 0xFFFE) or c <= 0x08
                or c == 0x0B or 0x0E <= c <= 0x1F or 0x7F <= c <= 0x9F or c > 0x10FFFF)


def _md_unescape_all(text: str) -> str:
    def one(m: re.Match) -> str:
        if m.group(1):
            return m.group(1)
        name = m.group(2)
        if name in _MD_ENTITIES:
            return _MD_ENTITIES[name]
        num = re.fullmatch(r"#([0-9]{1,8})", name)
        hexa = re.fullmatch(r"#x([a-f0-9]{1,8})", name, re.IGNORECASE)
        code = int(num.group(1)) if num else int(hexa.group(1), 16) if hexa else None
        return chr(code) if code is not None and _md_code_ok(code) else m.group(0)

    if "\\" not in text and "&" not in text:
        return text
    return _MD_UNESCAPE.sub(one, text)


def _md_normalize_reference(text: str) -> str:
    return _MD_TRIM_RE.sub(" ", _md_trim(text)).lower().upper()


# -- mdurl: parse, format, encode, decode, and punycode for host names

_URL_PROTOCOL = re.compile(r"^([a-z0-9.+-]+:)", re.IGNORECASE)
_URL_PORT = re.compile(r":[0-9]*$")
_URL_PART = re.compile(r"^[+a-z0-9A-Z_-]{0,63}$")
_URL_PART_START = re.compile(r"^([+a-z0-9A-Z_-]{0,63})(.*)$")
_URL_DELIMS = ("<", ">", '"', "`", " ", "\r", "\n", "\t")
_URL_NON_HOST = ("%", "/", "?", ";", "#", "'", "{", "}", "|", "\\", "^", "`") + _URL_DELIMS
_URL_SLASHED = {"http", "https", "ftp", "gopher", "file", "http:", "https:", "ftp:", "gopher:", "file:"}
_URL_HOSTLESS = {"javascript", "javascript:"}


def _url_parse(url: str) -> dict:
    """mdurl's parse with `slashes_denote_host`, as markdown-it calls it."""
    u = dict(protocol=None, slashes=False, auth=None, port=None, hostname=None, hash=None, search=None,
             pathname=None)
    rest, lower, proto = url.strip(), "", ""
    m = _URL_PROTOCOL.match(rest)
    if m:
        proto = m.group()
        lower = proto.lower()
        u["protocol"] = proto
        rest = rest[len(proto):]
    slashes = rest.startswith("//")
    if slashes and not (proto and proto in _URL_HOSTLESS):
        rest = rest[2:]
        u["slashes"] = True
    if proto not in _URL_HOSTLESS and (slashes or (proto and proto not in _URL_SLASHED)):
        ends = [x for x in (rest.find(c) for c in ("/", "?", "#")) if x != -1]
        host_end = min(ends) if ends else -1
        at = rest.rfind("@") if host_end == -1 else rest.rfind("@", 0, host_end + 1)
        if at != -1:
            u["auth"], rest = rest[:at], rest[at + 1:]
        ends = [x for x in (rest.find(c) for c in _URL_NON_HOST) if x != -1]
        host_end = min(ends) if ends else len(rest)
        if host_end > 0 and rest[host_end - 1] == ":":
            host_end -= 1
        host, rest = rest[:host_end], rest[host_end:]
        port = _URL_PORT.search(host)
        if port:
            if port.group() != ":":
                u["port"] = port.group()[1:]
            host = host[:-len(port.group())]
        if host:
            u["hostname"] = host
        u["hostname"] = u["hostname"] or ""
        six = u["hostname"].startswith("[") and u["hostname"].endswith("]")
        if not six:
            parts = u["hostname"].split(".")
            for i, part in enumerate(parts):
                if not part or _URL_PART.search(part):
                    continue
                if not _URL_PART.search("".join("x" if ord(c) > 127 else c for c in part)):
                    valid, not_host = parts[:i], parts[i + 1:]
                    bit = _URL_PART_START.search(part)
                    if bit:
                        valid.append(bit.group(1))
                        not_host.insert(0, bit.group(2))
                    if not_host:
                        rest = ".".join(not_host) + rest
                    u["hostname"] = ".".join(valid)
                    break
        if len(u["hostname"]) > 255:
            u["hostname"] = ""
        if six:
            u["hostname"] = u["hostname"][1:-1]
    at = rest.find("#")
    if at != -1:
        u["hash"], rest = rest[at:], rest[:at]
    at = rest.find("?")
    if at != -1:
        u["search"], rest = rest[at:], rest[:at]
    if rest:
        u["pathname"] = rest
    if lower in _URL_SLASHED and u["hostname"] and not u["pathname"]:
        u["pathname"] = ""
    return u


def _url_format(u: dict) -> str:
    host = u["hostname"] or ""
    return ((u["protocol"] or "") + ("//" if u["slashes"] else "") + (u["auth"] + "@" if u["auth"] else "")
            + ("[" + host + "]" if host and ":" in host else host) + (":" + u["port"] if u["port"] else "")
            + (u["pathname"] or "") + (u["search"] or "") + (u["hash"] or ""))


_URL_KEEP = string.ascii_letters + string.digits + ";/?:@&=+$,-_.!~*'()#"


def _url_encode(text: str) -> str:
    out, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        code = ord(ch)
        if code == 0x25 and i + 2 < n and all(c in string.hexdigits for c in text[i + 1:i + 3]):
            out.append(text[i:i + 3])
            i += 3
            continue
        if code < 128:
            out.append(ch if ch in _URL_KEEP else "%%%02X" % code)
        elif 0xD800 <= code <= 0xDFFF:
            if code <= 0xDBFF and i + 1 < n and 0xDC00 <= ord(text[i + 1]) <= 0xDFFF:
                out.append(urllib.parse.quote(ch + text[i + 1]))
                i += 1
            else:
                out.append("%EF%BF%BD")
        else:
            out.append(urllib.parse.quote(ch))
        i += 1
    return "".join(out)


def _url_decode(text: str, exclude: str) -> str:
    def one(m: re.Match) -> str:
        seq, out, i = m.group(), "", 0
        while i < len(seq):
            b1 = int(seq[i + 1:i + 3], 16)
            if b1 < 0x80:
                out += "%%%02X" % b1 if chr(b1) in exclude else chr(b1)
                i += 3
                continue
            size = 2 if (b1 & 0xE0) == 0xC0 else 3 if (b1 & 0xF0) == 0xE0 else 4 if (b1 & 0xF8) == 0xF0 else 0
            if size and i + 3 * (size - 1) < len(seq):
                more = [int(seq[i + 3 * k + 1:i + 3 * k + 3], 16) for k in range(1, size)]
                if all((b & 0xC0) == 0x80 for b in more):
                    try:
                        out += bytes([b1, *more]).decode()
                    except UnicodeDecodeError:
                        out += "\ufffd" * size
                    i += 3 * size
                    continue
            out += "\ufffd"
            i += 3
        return out

    return re.sub(r"(%[a-f0-9]{2})+", one, text, flags=re.IGNORECASE)


def _puny_map(host: str, fn) -> str:
    parts = host.split("@")
    head = ""
    if len(parts) > 1:
        head, host = parts[0] + "@", parts[1]
    return head + ".".join(fn(label) for label in re.split(r"[\x2E\u3002\uFF0E\uFF61]", host))


def _puny_ascii(host: str) -> str:
    return _puny_map(host, lambda x: "xn--" + codecs.encode(x, "punycode").decode()
                     if re.search(r"[^\0-\x7E]", x) else x)


def _puny_unicode(host: str) -> str:
    return _puny_map(host, lambda x: codecs.decode(x[4:].lower(), "punycode") if x.startswith("xn--") else x)


def _md_normalize_link(url: str) -> str:
    u = _url_parse(url)
    if u["hostname"] and (not u["protocol"] or u["protocol"] in ("http:", "https:", "mailto:")):
        try:
            u["hostname"] = _puny_ascii(u["hostname"])
        except Exception:  # noqa: BLE001 - markdown-it's own `suppress(Exception)`
            pass
    if not u["hostname"] or ":" not in u["hostname"]:
        return _url_encode(_url_format(u))
    for key in ("protocol", "auth", "pathname", "search", "hash"):
        u[key] = u[key] and _url_encode(u[key])
    u["hostname"] = _url_encode(u["hostname"])
    return _url_format(u)


def _md_normalize_link_text(url: str) -> str:
    u = _url_parse(url)
    if u["hostname"] and (not u["protocol"] or u["protocol"] in ("http:", "https:", "mailto:")):
        try:
            u["hostname"] = _puny_unicode(u["hostname"])
        except Exception:  # noqa: BLE001 - markdown-it's own `suppress(Exception)`
            pass
    return _url_decode(_url_format(u), ";/?:@&=+$,#%")


def _md_validate_link(url: str) -> bool:
    url = url.strip().lower()
    return bool(re.search(r"^data:image\/(gif|png|jpeg|webp);", url)) \
        if re.search(r"^(vbscript|javascript|file|data):", url) else True


# -- the link helpers

def _md_link_destination(text: str, pos: int, end: int):
    """(ok, pos, the destination unescaped)."""
    start = pos
    if pos < len(text) and text[pos] == "<":
        pos += 1
        while pos < end:
            ch = text[pos]
            if ch == "\n" or ch == "<":
                return False, 0, ""
            if ch == ">":
                return True, pos + 1, _md_unescape_all(text[start + 1:pos])
            if ch == "\\" and pos + 1 < end:
                pos += 2
                continue
            pos += 1
        return False, 0, ""
    level = 0
    while pos < end:
        code = ord(text[pos]) if pos < len(text) else None
        if code is None or code == 0x20 or code < 0x20 or code == 0x7F:
            break
        if code == 0x5C and pos + 1 < end:
            if text[pos + 1] == " ":
                break
            pos += 2
            continue
        if code == 0x28:
            level += 1
            if level > 32:
                return False, 0, ""
        if code == 0x29:
            if level == 0:
                break
            level -= 1
        pos += 1
    if start == pos or level != 0:
        return False, 0, ""
    return True, pos, _md_unescape_all(text[start:pos])


class _MdTitle:
    __slots__ = ("ok", "can_continue", "pos", "str", "marker")

    def __init__(self):
        self.ok = self.can_continue = False
        self.pos, self.str, self.marker = 0, "", 0


def _md_link_title(text: str, start: int, end: int, prev: _MdTitle | None = None) -> _MdTitle:
    pos, state = start, _MdTitle()
    if prev is not None:
        state.str, state.marker = prev.str, prev.marker
    else:
        if pos >= end:
            return state
        marker = text[pos] if pos < len(text) else None
        if marker not in ('"', "'", "("):
            return state
        start += 1
        pos += 1
        state.marker = ")" if marker == "(" else marker
    while pos < end:
        ch = text[pos]
        if ch == state.marker:
            state.pos, state.ok = pos + 1, True
            state.str += _md_unescape_all(text[start:pos])
            return state
        if ch == "(" and state.marker == ")":
            return state
        if ch == "\\" and pos + 1 < end:
            pos += 1
        pos += 1
    state.can_continue = True
    state.str += _md_unescape_all(text[start:pos])
    return state


def _md_link_label(state, start: int, no_nested: bool = False) -> int:
    old, found, level = state.pos, False, 1
    state.pos = start + 1
    while state.pos < state.posMax:
        marker = state.src[state.pos]
        if marker == "]":
            level -= 1
            if level == 0:
                found = True
                break
        before = state.pos
        _md_skip_token(state)
        if marker == "[":
            if before == state.pos - 1:
                level += 1
            elif no_nested:
                state.pos = old
                return -1
    end = state.pos if found else -1
    state.pos = old
    return end


# -- the block rules

class _MdBlock:
    """markdown-it's StateBlock."""

    def __init__(self, src: str, env: dict, tokens: list):
        self.src, self.env, self.tokens = src, env, tokens
        self.bMarks, self.eMarks, self.tShift, self.sCount, self.bsCount = [], [], [], [], []
        start, length = 0, len(src)
        while start < length:
            end = src.find("\n", start)
            if end < 0:
                end = length
            indent = offset = 0
            pos = start
            while pos < end:
                ch = src[pos]
                if ch != " " and ch != "\t":
                    break
                indent += 1
                offset += 4 - offset % 4 if ch == "\t" else 1
                pos += 1
            if pos == end == length:
                break
            self.bMarks.append(start)
            self.eMarks.append(end)
            self.tShift.append(indent)
            self.sCount.append(offset)
            self.bsCount.append(0)
            start = end + 1 if end < length else length
        for marks in (self.bMarks, self.eMarks):
            marks.append(length)
        for marks in (self.tShift, self.sCount, self.bsCount):
            marks.append(0)
        self.blkIndent = self.line = 0
        self.lineMax = len(self.bMarks) - 1
        self.tight = False
        self.listIndent = -1
        self.parentType = "root"
        self.level = 0

    def push(self, kind: str, tag: str, nesting: int) -> _MdToken:
        token = _MdToken(kind, tag, nesting)
        if nesting < 0:
            self.level -= 1
        token.level = self.level
        if nesting > 0:
            self.level += 1
        self.tokens.append(token)
        return token

    def isEmpty(self, line: int) -> bool:  # noqa: N802 - markdown-it's names, here and below
        return self.bMarks[line] + self.tShift[line] >= self.eMarks[line]

    def skipEmptyLines(self, line: int) -> int:  # noqa: N802
        while line < self.lineMax and self.bMarks[line] + self.tShift[line] >= self.eMarks[line]:
            line += 1
        return line

    def skipSpaces(self, pos: int) -> int:  # noqa: N802
        while pos < len(self.src) and _md_space(self.src[pos]):
            pos += 1
        return pos

    def skipSpacesBack(self, pos: int, least: int) -> int:  # noqa: N802
        if pos <= least:
            return pos
        while pos > least:
            pos -= 1
            if not _md_space(self.src[pos]):
                return pos + 1
        return pos

    def skipCharsStr(self, pos: int, ch: str) -> int:  # noqa: N802
        while pos < len(self.src) and self.src[pos] == ch:
            pos += 1
        return pos

    def skipCharsStrBack(self, pos: int, ch: str, least: int) -> int:  # noqa: N802
        if pos <= least:
            return pos
        while pos > least:
            pos -= 1
            if ch != self.src[pos]:
                return pos + 1
        return pos

    def getLines(self, begin: int, end: int, indent: int, keep_last_lf: bool) -> str:  # noqa: N802
        if begin >= end:
            return ""
        out = []
        for line in range(begin, end):
            line_indent = 0
            line_start = first = self.bMarks[line]
            last = self.eMarks[line] + 1 if line + 1 < end or keep_last_lf else self.eMarks[line]
            while first < last and line_indent < indent:
                ch = self.src[first]
                if _md_space(ch):
                    line_indent += 4 - (line_indent + self.bsCount[line]) % 4 if ch == "\t" else 1
                elif first - line_start < self.tShift[line]:
                    line_indent += 1
                else:
                    break
                first += 1
            prefix = " " * (line_indent - indent) if line_indent > indent else ""
            out.append(prefix + self.src[first:last])
        return "".join(out)

    def is_code_block(self, line: int) -> bool:
        return self.sCount[line] - self.blkIndent >= 4

    def at(self, pos: int):
        return self.src[pos] if 0 <= pos < len(self.src) else None


def _md_table_split(text: str) -> list[str]:
    out, pos, escaped, last, current = [], 0, False, 0, ""
    while pos < len(text):
        ch = text[pos]
        if ch == "|":
            if not escaped:
                out.append(current + text[last:pos])
                current, last = "", pos + 1
            else:
                current += text[last:pos - 1]
                last = pos
        escaped = ch == "\\"
        pos += 1
    out.append(current + text[last:])
    return out


def _md_table(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    if start + 2 > end:
        return False
    nxt = start + 1
    if state.sCount[nxt] < state.blkIndent or state.is_code_block(nxt):
        return False
    pos = state.bMarks[nxt] + state.tShift[nxt]
    if pos >= state.eMarks[nxt]:
        return False
    first = state.src[pos]
    pos += 1
    if first not in "|-:" or pos >= state.eMarks[nxt]:
        return False
    second = state.src[pos]
    pos += 1
    if second not in "|-:" and not _md_space(second) or first == "-" and _md_space(second):
        return False
    while pos < state.eMarks[nxt]:
        if state.src[pos] not in "|-:" and not _md_space(state.src[pos]):
            return False
        pos += 1
    line = lambda k: state.src[state.bMarks[k] + state.tShift[k]:state.eMarks[k]]  # noqa: E731
    columns = line(nxt).split("|")
    aligns = []
    for i, cell in enumerate(columns):
        t = _md_trim(cell)
        if not t:
            if i == 0 or i == len(columns) - 1:
                continue
            return False
        if not re.search(r"^:?-+:?$", t):
            return False
        aligns.append("center" if t[-1] == ":" and t[0] == ":" else "right" if t[-1] == ":" else
                      "left" if t[0] == ":" else "")
    text = _md_trim(line(start))
    if "|" not in text or state.is_code_block(start):
        return False
    columns = _md_table_split(text)
    if columns and columns[0] == "":
        columns.pop(0)
    if columns and columns[-1] == "":
        columns.pop()
    count = len(columns)
    if count == 0 or count != len(aligns):
        return False
    if silent:
        return True
    old_parent, state.parentType = state.parentType, "table"
    terminators = _md_rules("blockquote")
    token = state.push("table_open", "table", 1)
    token.map = table_lines = [start, 0]
    state.push("thead_open", "thead", 1).map = [start, start + 1]
    state.push("tr_open", "tr", 1).map = [start, start + 1]
    for i in range(len(columns)):
        state.push("th_open", "th", 1)
        token = state.push("inline", "", 0)
        token.map, token.content, token.children = [start, start + 1], _md_trim(columns[i]), []
        state.push("th_close", "th", -1)
    state.push("tr_close", "tr", -1)
    state.push("thead_close", "thead", -1)
    filled, body, nxt = 0, None, start + 2
    while nxt < end:
        if state.sCount[nxt] < state.blkIndent:
            break
        if any(rule(state, nxt, end, True) for rule in terminators):
            break
        text = _md_trim(line(nxt))
        if not text or state.is_code_block(nxt):
            break
        columns = _md_table_split(text)
        if columns and columns[0] == "":
            columns.pop(0)
        if columns and columns[-1] == "":
            columns.pop()
        filled += count - len(columns)
        if filled > 0x10000:
            break
        if nxt == start + 2:
            token = state.push("tbody_open", "tbody", 1)
            token.map = body = [start + 2, 0]
        state.push("tr_open", "tr", 1).map = [nxt, nxt + 1]
        for i in range(count):
            state.push("td_open", "td", 1)
            token = state.push("inline", "", 0)
            token.map, token.children = [nxt, nxt + 1], []
            token.content = _md_trim(columns[i]) if i < len(columns) and columns[i] else ""
            state.push("td_close", "td", -1)
        state.push("tr_close", "tr", -1)
        nxt += 1
    if body:
        state.push("tbody_close", "tbody", -1)
        body[1] = nxt
    state.push("table_close", "table", -1)
    table_lines[1] = nxt
    state.parentType = old_parent
    state.line = nxt
    return True


def _md_code(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    if not state.is_code_block(start):
        return False
    last = nxt = start + 1
    while nxt < end:
        if state.isEmpty(nxt):
            nxt += 1
            continue
        if state.is_code_block(nxt):
            nxt += 1
            last = nxt
            continue
        break
    state.line = last
    token = state.push("code_block", "code", 0)
    token.content = state.getLines(start, last, 4 + state.blkIndent, False) + "\n"
    token.map = [start, state.line]
    return True


def _md_fence(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    pos, most = state.bMarks[start] + state.tShift[start], state.eMarks[start]
    if state.is_code_block(start) or pos + 3 > most:
        return False
    marker = state.src[pos]
    if marker not in ("~", "`"):
        return False
    mem = pos
    pos = state.skipCharsStr(pos, marker)
    length = pos - mem
    if length < 3:
        return False
    markup, params = state.src[mem:pos], state.src[pos:most]
    if marker == "`" and "`" in params:
        return False
    if silent:
        return True
    nxt, closed = start, False
    while True:
        nxt += 1
        if nxt >= end:
            break
        pos = mem = state.bMarks[nxt] + state.tShift[nxt]
        most = state.eMarks[nxt]
        if pos < most and state.sCount[nxt] < state.blkIndent:
            break
        if pos >= len(state.src):
            break
        if state.src[pos] != marker or state.is_code_block(nxt):
            continue
        pos = state.skipCharsStr(pos, marker)
        if pos - mem < length:
            continue
        pos = state.skipSpaces(pos)
        if pos < most:
            continue
        closed = True
        break
    length = state.sCount[start]
    state.line = nxt + (1 if closed else 0)
    token = state.push("fence", "code", 0)
    token.info, token.markup = params, markup
    token.content = state.getLines(start + 1, nxt, length, True)
    token.map = [start, state.line]
    return True


def _md_blockquote(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    old_max = state.lineMax
    pos, most = state.bMarks[start] + state.tShift[start], state.eMarks[start]
    if state.is_code_block(start) or state.at(pos) != ">":
        return False
    pos += 1
    if silent:
        return True
    lines, saved = [start, 0], []

    def marker_line(line: int, pos: int, most: int) -> bool:
        """The quote mark's line taken in: its marks moved past, as markdown-it does in two places."""
        initial = offset = state.sCount[line] + 1
        second = state.at(pos)
        adjust = False
        if second == " ":
            pos, initial, offset, after = pos + 1, initial + 1, offset + 1, True
        elif second == "\t":
            after = True
            if (state.bsCount[line] + offset) % 4 == 3:
                pos, initial, offset = pos + 1, initial + 1, offset + 1
            else:
                adjust = True
        else:
            after = False
        saved.append((state.bMarks[line], state.bsCount[line], state.sCount[line], state.tShift[line]))
        state.bMarks[line] = pos
        while pos < most:
            ch = state.src[pos]
            if not _md_space(ch):
                break
            offset += 4 - (offset + state.bsCount[line] + (1 if adjust else 0)) % 4 if ch == "\t" else 1
            pos += 1
        state.bsCount[line] = state.sCount[line] + 1 + (1 if after else 0)
        state.sCount[line] = offset - initial
        state.tShift[line] = pos - state.bMarks[line]
        return pos >= most

    empty = marker_line(start, pos, most)
    terminators = _md_rules("blockquote")
    old_parent, state.parentType = state.parentType, "blockquote"
    nxt = start + 1
    while nxt < end:
        outdented = state.sCount[nxt] < state.blkIndent
        pos, most = state.bMarks[nxt] + state.tShift[nxt], state.eMarks[nxt]
        if pos >= most:
            break
        if state.src[pos] == ">" and not outdented:
            empty = marker_line(nxt, pos + 1, most)
            nxt += 1
            continue
        if empty:
            break
        if any(rule(state, nxt, end, True) for rule in terminators):
            state.lineMax = nxt
            if state.blkIndent != 0:
                saved.append((state.bMarks[nxt], state.bsCount[nxt], state.sCount[nxt], state.tShift[nxt]))
                state.sCount[nxt] -= state.blkIndent
            break
        saved.append((state.bMarks[nxt], state.bsCount[nxt], state.sCount[nxt], state.tShift[nxt]))
        state.sCount[nxt] = -1
        nxt += 1
    old_indent, state.blkIndent = state.blkIndent, 0
    token = state.push("blockquote_open", "blockquote", 1)
    token.markup, token.map = ">", lines
    _md_tokenize(state, start, nxt)
    state.push("blockquote_close", "blockquote", -1).markup = ">"
    state.lineMax, state.parentType = old_max, old_parent
    lines[1] = state.line
    for i, (b, bs, s, t) in enumerate(saved):
        state.bMarks[i + start], state.bsCount[i + start], state.sCount[i + start], state.tShift[i + start] = \
            b, bs, s, t
    state.blkIndent = old_indent
    return True


def _md_hr(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    pos, most = state.bMarks[start] + state.tShift[start], state.eMarks[start]
    if state.is_code_block(start):
        return False
    marker = state.at(pos)
    if marker not in ("*", "-", "_"):
        return False
    pos += 1
    count = 1
    while pos < most:
        ch = state.src[pos]
        pos += 1
        if ch != marker and not _md_space(ch):
            return False
        if ch == marker:
            count += 1
    if count < 3:
        return False
    if silent:
        return True
    state.line = start + 1
    token = state.push("hr", "hr", 0)
    token.map, token.markup = [start, state.line], marker * (count + 1)
    return True


def _md_bullet_marker(state: _MdBlock, line: int) -> int:
    pos, most = state.bMarks[line] + state.tShift[line], state.eMarks[line]
    if state.at(pos) not in ("*", "-", "+"):
        return -1
    pos += 1
    if pos < most and not _md_space(state.src[pos]):
        return -1
    return pos


def _md_ordered_marker(state: _MdBlock, line: int) -> int:
    start = pos = state.bMarks[line] + state.tShift[line]
    most = state.eMarks[line]
    if pos + 1 >= most:
        return -1
    ch = state.src[pos]
    pos += 1
    if not "0" <= ch <= "9":
        return -1
    while True:
        if pos >= most:
            return -1
        ch = state.src[pos]
        pos += 1
        if "0" <= ch <= "9":
            if pos - start >= 10:
                return -1
            continue
        if ch in (")", "."):
            break
        return -1
    if pos < most and not _md_space(state.src[pos]):
        return -1
    return pos


def _md_list(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    ends_paragraph, tight = False, True
    if state.is_code_block(start):
        return False
    if state.listIndent >= 0 and state.sCount[start] - state.listIndent >= 4 and state.sCount[start] < state.blkIndent:
        return False
    if silent and state.parentType == "paragraph" and state.sCount[start] >= state.blkIndent:
        ends_paragraph = True
    after = _md_ordered_marker(state, start)
    if after >= 0:
        ordered = True
        first = state.bMarks[start] + state.tShift[start]
        value = int(state.src[first:after - 1])
        if ends_paragraph and value != 1:
            return False
    else:
        after = _md_bullet_marker(state, start)
        if after < 0:
            return False
        ordered = False
    if ends_paragraph and state.skipSpaces(after) >= state.eMarks[start]:
        return False
    char = state.src[after - 1]
    if silent:
        return True
    token = state.push("ordered_list_open" if ordered else "bullet_list_open", "ol" if ordered else "ul", 1)
    token.map = list_lines = [start, 0]
    token.markup = char
    nxt, prev_empty_end = start, False
    terminators = _md_rules("list")
    old_parent, state.parentType = state.parentType, "list"
    while nxt < end:
        pos, most = after, state.eMarks[nxt]
        initial = offset = state.sCount[nxt] + after - (state.bMarks[start] + state.tShift[start])
        while pos < most:
            ch = state.src[pos]
            if ch == "\t":
                offset += 4 - (offset + state.bsCount[nxt]) % 4
            elif ch == " ":
                offset += 1
            else:
                break
            pos += 1
        content = pos
        indent_after = 1 if content >= most else offset - initial
        if indent_after > 4:
            indent_after = 1
        indent = initial + indent_after
        token = state.push("list_item_open", "li", 1)
        token.markup = char
        token.map = item_lines = [start, 0]
        if ordered:
            token.info = state.src[first:after - 1]
        old_tight, old_tshift, old_scount = state.tight, state.tShift[start], state.sCount[start]
        old_list_indent = state.listIndent
        state.listIndent, state.blkIndent, state.tight = state.blkIndent, indent, True
        state.tShift[start] = content - state.bMarks[start]
        state.sCount[start] = offset
        if content >= most and state.isEmpty(start + 1):
            state.line = min(state.line + 2, end)
        else:
            _md_tokenize(state, start, end)
        if not state.tight or prev_empty_end:
            tight = False
        prev_empty_end = state.line - start > 1 and state.isEmpty(state.line - 1)
        state.blkIndent, state.listIndent = state.listIndent, old_list_indent
        state.tShift[start], state.sCount[start], state.tight = old_tshift, old_scount, old_tight
        state.push("list_item_close", "li", -1).markup = char
        nxt = start = state.line
        item_lines[1] = nxt
        if nxt >= end or state.sCount[nxt] < state.blkIndent or state.is_code_block(start):
            break
        if any(rule(state, nxt, end, True) for rule in terminators):
            break
        if ordered:
            after = _md_ordered_marker(state, nxt)
            if after < 0:
                break
            first = state.bMarks[nxt] + state.tShift[nxt]
        else:
            after = _md_bullet_marker(state, nxt)
            if after < 0:
                break
        if char != state.src[after - 1]:
            break
    state.push("ordered_list_close" if ordered else "bullet_list_close", "ol" if ordered else "ul", -1).markup = char
    list_lines[1] = nxt
    state.line = nxt
    state.parentType = old_parent
    del tight  # whether the list is tight changes no token the reader reads
    return True


def _md_next_line(state: _MdBlock, nxt: int) -> str | None:
    """A reference definition's next line, or None where it ends the definition."""
    if nxt >= state.lineMax or state.isEmpty(nxt):
        return None
    if not (state.is_code_block(nxt) or state.sCount[nxt] < 0):
        old, state.parentType = state.parentType, "reference"
        stop = any(rule(state, nxt, state.lineMax, True) for rule in _md_rules("reference"))
        state.parentType = old
        if stop:
            return None
    return state.src[state.bMarks[nxt] + state.tShift[nxt]:state.eMarks[nxt] + 1]


def _md_reference(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    pos, most = state.bMarks[start] + state.tShift[start], state.eMarks[start]
    nxt = start + 1
    if state.is_code_block(start) or state.src[pos] != "[":
        return False
    text = state.src[pos:most + 1]
    most = len(text)
    label_end = None
    pos = 1

    def more() -> None:
        nonlocal text, most, nxt
        line = _md_next_line(state, nxt)
        if line is not None:
            text += line
            most = len(text)
            nxt += 1

    while pos < most:
        ch = text[pos]
        if ch == "[":
            return False
        if ch == "]":
            label_end = pos
            break
        if ch == "\n":
            more()
        elif ch == "\\":
            pos += 1
            if pos < most and text[pos] == "\n":
                more()
        pos += 1
    if label_end is None or label_end < 0 or label_end + 1 >= len(text) or text[label_end + 1] != ":":
        return False
    pos = label_end + 2
    while pos < most:
        ch = text[pos]
        if ch == "\n":
            more()
        elif not _md_space(ch):
            break
        pos += 1
    ok, dest_pos, dest = _md_link_destination(text, pos, most)
    if not ok:
        return False
    href = _md_normalize_link(dest)
    if not _md_validate_link(href):
        return False
    pos = dest_end = dest_pos
    dest_line = nxt
    start_pos = pos
    while pos < most:
        ch = text[pos]
        if ch == "\n":
            more()
        elif not _md_space(ch):
            break
        pos += 1
    title = _md_link_title(text, pos, most)
    while title.can_continue:
        line = _md_next_line(state, nxt)
        if line is None:
            break
        text += line
        pos = most
        most = len(text)
        nxt += 1
        title = _md_link_title(text, pos, most, title)
    if pos < most and start_pos != pos and title.ok:
        said, pos = title.str, title.pos
    else:
        said, pos, nxt = "", dest_end, dest_line
    while pos < most and _md_space(text[pos]):
        pos += 1
    if pos < most and text[pos] != "\n" and said:
        said, pos, nxt = "", dest_end, dest_line
        while pos < most and _md_space(text[pos]):
            pos += 1
    if pos < most and text[pos] != "\n":
        return False
    label = _md_normalize_reference(text[1:label_end])
    if not label:
        return False
    if silent:
        return True
    refs = state.env.setdefault("references", {})
    state.line = nxt
    refs.setdefault(label, {"title": said, "href": href})
    return True


_MD_HTML_NAMES = ("address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|dialog|"
                  "dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h1|h2|h3|h4|h5|h6|head|header|"
                  "hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|search|"
                  "section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul")
_MD_ATTR = r"""(?:\s+[a-zA-Z_:][a-zA-Z0-9:._-]*(?:\s*=\s*(?:[^"'=<>`\x00-\x20]+|'[^']*'|"[^"]*"))?)"""
_MD_OPEN_TAG = r"<[A-Za-z][A-Za-z0-9\-]*" + _MD_ATTR + r"*\s*\/?>"
_MD_CLOSE_TAG = r"<\/[A-Za-z][A-Za-z0-9\-]*\s*>"
_MD_HTML_TAG = re.compile("(?:" + _MD_OPEN_TAG + "|" + _MD_CLOSE_TAG + r"|<!---?>|<!--(?:[^-]|-[^-]|--[^>])*-->"
                          r"|<[?][\s\S]*?[?]>|<![A-Za-z][^>]*>|<!\[CDATA\[[\s\S]*?\]\]>)")
_MD_HTML_BLOCKS = (
    (re.compile(r"^<(?a:(script|pre|style|textarea))(?=(\s|>|$))", re.IGNORECASE),
     re.compile(r"<\/(?a:(script|pre|style|textarea))>", re.IGNORECASE), True),
    (re.compile(r"^<!--"), re.compile(r"-->"), True),
    (re.compile(r"^<\?"), re.compile(r"\?>"), True),
    (re.compile(r"^<![A-Za-z]"), re.compile(r">"), True),
    (re.compile(r"^<!\[CDATA\["), re.compile(r"\]\]>"), True),
    (re.compile("^</?(?a:(" + _MD_HTML_NAMES + "))(?=(\\s|/?>|$))", re.IGNORECASE), re.compile(r"^$"), True),
    (re.compile("^(?:" + _MD_OPEN_TAG + "|" + _MD_CLOSE_TAG + ")\\s*$"), re.compile(r"^$"), False),
)


def _md_html_block(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    pos, most = state.bMarks[start] + state.tShift[start], state.eMarks[start]
    if state.is_code_block(start) or state.at(pos) != "<":
        return False
    text = state.src[pos:most]
    seq = next((s for s in _MD_HTML_BLOCKS if s[0].search(text)), None)
    if not seq:
        return False
    if silent:
        return seq[2]
    nxt = start + 1
    blank_ends = bool(seq[1].search(""))
    if not seq[1].search(text):
        while nxt < end:
            if state.sCount[nxt] < state.blkIndent and (blank_ends or not state.isEmpty(nxt)):
                break
            text = state.src[state.bMarks[nxt] + state.tShift[nxt]:state.eMarks[nxt]]
            if seq[1].search(text):
                if text:
                    nxt += 1
                break
            nxt += 1
    state.line = nxt
    token = state.push("html_block", "", 0)
    token.map = [start, nxt]
    token.content = state.getLines(start, nxt, state.blkIndent, True)
    return True


def _md_heading(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    pos, most = state.bMarks[start] + state.tShift[start], state.eMarks[start]
    if state.is_code_block(start):
        return False
    if state.at(pos) != "#" or pos >= most:
        return False
    level = 1
    pos += 1
    ch = state.at(pos)
    while ch == "#" and pos < most and level <= 6:
        level += 1
        pos += 1
        ch = state.at(pos)
    if level > 6 or (pos < most and not _md_space(ch)):
        return False
    if silent:
        return True
    most = state.skipSpacesBack(most, pos)
    tmp = state.skipCharsStrBack(most, "#", pos)
    if tmp > pos and _md_space(state.src[tmp - 1]):
        most = tmp
    state.line = start + 1
    token = state.push("heading_open", "h" + str(level), 1)
    token.markup, token.map = "#" * level, [start, state.line]
    token = state.push("inline", "", 0)
    token.content, token.map, token.children = _md_trim(state.src[pos:most]), [start, state.line], []
    state.push("heading_close", "h" + str(level), -1)
    return True


def _md_lheading(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    level, nxt = None, start + 1
    terminators = _md_rules("paragraph")
    if state.is_code_block(start):
        return False
    # not set back where no underline is found, as markdown-it leaves it
    old_parent, state.parentType = state.parentType, "paragraph"
    while nxt < end and not state.isEmpty(nxt):
        if state.sCount[nxt] - state.blkIndent > 3:
            nxt += 1
            continue
        if state.sCount[nxt] >= state.blkIndent:
            pos, most = state.bMarks[nxt] + state.tShift[nxt], state.eMarks[nxt]
            if pos < most:
                marker = state.src[pos]
                if marker in ("-", "="):
                    pos = state.skipSpaces(state.skipCharsStr(pos, marker))
                    if pos >= most:
                        level = 1 if marker == "=" else 2
                        break
        if state.sCount[nxt] < 0:
            nxt += 1
            continue
        if any(rule(state, nxt, end, True) for rule in terminators):
            break
        nxt += 1
    if not level:
        return False
    content = _md_trim(state.getLines(start, nxt, state.blkIndent, False))
    state.line = nxt + 1
    token = state.push("heading_open", "h" + str(level), 1)
    token.markup, token.map = marker, [start, state.line]
    token = state.push("inline", "", 0)
    token.content, token.map, token.children = content, [start, state.line - 1], []
    state.push("heading_close", "h" + str(level), -1)
    state.parentType = old_parent
    return True


def _md_paragraph(state: _MdBlock, start: int, end: int, silent: bool) -> bool:
    nxt = start + 1
    terminators = _md_rules("paragraph")
    end = state.lineMax
    old_parent, state.parentType = state.parentType, "paragraph"
    while nxt < end:
        if state.isEmpty(nxt):
            break
        if state.sCount[nxt] - state.blkIndent > 3 or state.sCount[nxt] < 0:
            nxt += 1
            continue
        if any(rule(state, nxt, end, True) for rule in terminators):
            break
        nxt += 1
    content = _md_trim(state.getLines(start, nxt, state.blkIndent, False))
    state.line = nxt
    state.push("paragraph_open", "p", 1).map = [start, state.line]
    token = state.push("inline", "", 0)
    token.content, token.map, token.children = content, [start, state.line], []
    state.push("paragraph_close", "p", -1)
    state.parentType = old_parent
    return True


# The block rules in markdown-it's order, each with the rules it may end, its `alt`.
_MD_BLOCK_RULES = (
    (_md_table, ("paragraph", "reference")),
    (_md_code, ()),
    (_md_fence, ("paragraph", "reference", "blockquote", "list")),
    (_md_blockquote, ("paragraph", "reference", "blockquote", "list")),
    (_md_hr, ("paragraph", "reference", "blockquote", "list")),
    (_md_list, ("paragraph", "reference", "blockquote")),
    (_md_reference, ()),
    (_md_html_block, ("paragraph", "reference", "blockquote")),
    (_md_heading, ("paragraph", "reference", "blockquote")),
    (_md_lheading, ()),
    (_md_paragraph, ()),
)
_MD_ALT: dict = {}


def _md_rules(alt: str) -> list:
    if alt not in _MD_ALT:
        _MD_ALT[alt] = [rule for rule, alts in _MD_BLOCK_RULES if not alt or alt in alts]
    return _MD_ALT[alt]


def _md_tokenize(state: _MdBlock, start: int, end: int) -> None:
    rules = _md_rules("")
    line, empty = start, False
    while line < end:
        state.line = line = state.skipEmptyLines(line)
        if line >= end or state.sCount[line] < state.blkIndent:
            break
        if state.level >= _MD_NESTING:
            state.line = end
            break
        for rule in rules:
            if rule(state, line, end, False):
                break
        state.tight = not empty
        line = state.line
        if line - 1 < end and state.isEmpty(line - 1):
            empty = True
        if line < end and state.isEmpty(line):
            empty = True
            line += 1
            state.line = line


# -- the inline rules

class _MdInline:
    """markdown-it's StateInline; a delimiter is a list [marker, length, token, end, open, close]."""

    def __init__(self, src: str, env: dict, tokens: list):
        self.src, self.env, self.tokens = src, env, tokens
        self.metas: list = [None] * len(tokens)
        self.pos, self.posMax, self.level = 0, len(src), 0
        self.pending, self.pendingLevel = "", 0
        self.cache: dict = {}
        self.delimiters: list = []
        self.prev: list = []
        self.backticks: dict | None = None
        self.terminators: dict = {}

    def last(self, term: str) -> int:
        if term not in self.terminators:
            self.terminators[term] = self.src.rfind(term)
        return self.terminators[term]

    def push_pending(self) -> _MdToken:
        token = _MdToken("text", "", 0)
        token.content, token.level = self.pending, self.pendingLevel
        self.tokens.append(token)
        self.pending = ""
        return token

    def push(self, kind: str, tag: str, nesting: int) -> _MdToken:
        if self.pending:
            self.push_pending()
        token = _MdToken(kind, tag, nesting)
        meta = None
        if nesting < 0:
            self.level -= 1
            self.delimiters = self.prev.pop()
        token.level = self.level
        if nesting > 0:
            self.level += 1
            self.prev.append(self.delimiters)
            self.delimiters = []
            meta = self.delimiters
        self.pendingLevel = self.level
        self.tokens.append(token)
        self.metas.append(meta)
        return token

    def scan(self, start: int, split_word: bool) -> tuple[bool, bool, int]:
        pos, marker = start, self.src[start]
        last = self.src[start - 1] if start > 0 else " "
        while pos < self.posMax and self.src[pos] == marker:
            pos += 1
        count = pos - start
        nxt = self.src[pos] if pos < self.posMax else " "
        last_punct, next_punct = _md_punct(last), _md_punct(nxt)
        last_white, next_white = _md_white(ord(last)), _md_white(ord(nxt))
        left = not (next_white or (next_punct and not (last_white or last_punct)))
        right = not (last_white or (last_punct and not (next_white or next_punct)))
        return (left and (split_word or not right or last_punct), right and (split_word or not left or next_punct),
                count)


_MD_STOPS = re.compile("[" + re.escape("\n!#$%&*+-:<=>@[\\]^_`{}~") + "]")


def _mdi_text(state: _MdInline, silent: bool) -> bool:
    stop = _MD_STOPS.search(state.src, state.pos)
    pos = stop.start() if stop else state.posMax
    if pos == state.pos:
        return False
    if not silent:
        state.pending += state.src[state.pos:pos]
    state.pos = pos
    return True


def _mdi_newline(state: _MdInline, silent: bool) -> bool:
    pos = state.pos
    if state.src[pos] != "\n":
        return False
    last = len(state.pending) - 1
    if not silent:
        if last >= 0 and state.pending[last] == " ":
            if last >= 1 and state.pending[last - 1] == " ":
                ws = last - 1
                while ws >= 1 and state.pending[ws - 1] == " ":
                    ws -= 1
                state.pending = state.pending[:ws]
                state.push("hardbreak", "br", 0)
            else:
                state.pending = state.pending[:-1]
                state.push("softbreak", "br", 0)
        else:
            state.push("softbreak", "br", 0)
    pos += 1
    while pos < state.posMax and _md_space(state.src[pos]):
        pos += 1
    state.pos = pos
    return True


def _mdi_escape(state: _MdInline, silent: bool) -> bool:
    pos = state.pos
    if state.src[pos] != "\\":
        return False
    pos += 1
    if pos >= state.posMax:
        return False
    ch = state.src[pos]
    if ch == "\n":
        if not silent:
            state.push("hardbreak", "br", 0)
        pos += 1
        while pos < state.posMax and _md_space(state.src[pos]):
            pos += 1
        state.pos = pos
        return True
    escaped = ch
    if 0xD800 <= ord(ch) <= 0xDBFF and pos + 1 < state.posMax and 0xDC00 <= ord(state.src[pos + 1]) <= 0xDFFF:
        escaped += state.src[pos + 1]
        pos += 1
    if not silent:
        token = state.push("text_special", "", 0)
        token.content = escaped if ch in _MD_ASCII_PUNCT else "\\" + escaped
    state.pos = pos + 1
    return True


def _mdi_backticks(state: _MdInline, silent: bool) -> bool:
    start = state.pos
    if state.src[start] != "`":
        return False
    pos = start + 1
    while pos < state.posMax and state.src[pos] == "`":
        pos += 1
    marker = state.src[start:pos]
    if state.backticks is None:
        state.backticks, at = {}, 0
        while (found := state.src.find("`", at)) != -1:
            at = found + 1
            while at < len(state.src) and state.src[at] == "`":
                at += 1
            state.backticks[at - found] = found
    if state.backticks.get(len(marker), -1) >= pos:
        end = pos
        while (begin := state.src.find("`", end)) != -1 and begin < state.posMax:
            end = begin + 1
            while end < len(state.src) and state.src[end] == "`":
                end += 1
            if end > state.posMax:
                break
            if end - begin == len(marker):
                if not silent:
                    token = state.push("code_inline", "code", 0)
                    token.markup = marker
                    lines = state.src[pos:begin]
                    content = lines.replace("\n", " ")
                    if content.startswith(" ") and content.endswith(" ") and any(c != " " for c in content):
                        content, lines = content[1:-1], lines[1:-1]
                    token.content, token.lines = content, lines
                state.pos = end
                return True
    if not silent:
        state.pending += marker
    state.pos = pos
    return True


def _mdi_strikethrough(state: _MdInline, silent: bool) -> bool:
    if silent or state.src[state.pos] != "~":
        return False
    can_open, can_close, length = state.scan(state.pos, True)
    total = length
    if length < 2:
        return False
    if length > 2:  # three tildes or more are text, as Google's import keeps them (EM-521 raw and the live run's B8,
        # `~~~tildes~~~`), and as GFM's strikethrough is one or two; markdown-it strikes the pair inside them
        state.push("text", "", 0).content = "~" * length
        state.pos += total
        return True
    if length % 2:
        state.push("text", "", 0).content = "~"
        length -= 1
    for _ in range(0, length, 2):
        state.push("text", "", 0).content = "~~"
        state.delimiters.append([ord("~"), 0, len(state.tokens) - 1, -1, can_open, can_close])
    state.pos += total
    return True


def _mdi_emphasis(state: _MdInline, silent: bool) -> bool:
    marker = state.src[state.pos]
    if silent or marker not in ("_", "*"):
        return False
    can_open, can_close, length = state.scan(state.pos, marker == "*")
    for _ in range(length):
        state.push("text", "", 0).content = marker
        state.delimiters.append([ord(marker), length, len(state.tokens) - 1, -1, can_open, can_close])
    state.pos += length
    return True


def _mdi_link(state: _MdInline, silent: bool) -> bool:
    href, label, old, most, start = "", None, state.pos, state.posMax, state.pos
    reference = True
    if state.src[state.pos] != "[":
        return False
    label_start = state.pos + 1
    label_end = _md_link_label(state, state.pos, True)
    if label_end < 0:
        return False
    pos = label_end + 1
    if pos < most and state.src[pos] == "(":
        reference = False
        pos += 1
        while pos < most and (_md_space(state.src[pos]) or state.src[pos] == "\n"):
            pos += 1
        if pos >= most:
            return False
        start = pos
        ok, dest_pos, dest = _md_link_destination(state.src, pos, state.posMax)
        if ok:
            href = _md_normalize_link(dest)
            if _md_validate_link(href):
                pos = dest_pos
            else:
                href = ""
            start = pos
            while pos < most and (_md_space(state.src[pos]) or state.src[pos] == "\n"):
                pos += 1
            title = _md_link_title(state.src, pos, state.posMax)
            if pos < most and start != pos and title.ok:
                pos = title.pos
                while pos < most and (_md_space(state.src[pos]) or state.src[pos] == "\n"):
                    pos += 1
        if pos >= most or state.src[pos] != ")":
            reference = True
        pos += 1
    if reference:
        if "references" not in state.env:
            return False
        if pos < most and state.src[pos] == "[":
            start = pos + 1
            pos = _md_link_label(state, pos)
            if pos >= 0:
                label = state.src[start:pos]
                pos += 1
            else:
                pos = label_end + 1
        else:
            pos = label_end + 1
        if not label:
            label = state.src[label_start:label_end]
        ref = state.env["references"].get(_md_normalize_reference(label))
        if not ref:
            state.pos = old
            return False
        href = ref["href"]
    if not silent:
        state.pos, state.posMax = label_start, label_end
        state.push("link_open", "a", 1).attrs = {"href": href}
        _mdi_tokenize(state)
        state.push("link_close", "a", -1)
    state.pos, state.posMax = pos, most
    return True


def _mdi_image(state: _MdInline, silent: bool) -> bool:
    label, href, old, most = None, "", state.pos, state.posMax
    if state.src[state.pos] != "!":
        return False
    if state.pos + 1 < state.posMax and state.src[state.pos + 1] != "[":
        return False
    label_start = state.pos + 2
    label_end = _md_link_label(state, state.pos + 1, False)
    if label_end < 0:
        return False
    pos = label_end + 1
    if pos < most and state.src[pos] == "(":
        pos += 1
        while pos < most and (_md_space(state.src[pos]) or state.src[pos] == "\n"):
            pos += 1
        if pos >= most:
            return False
        ok, dest_pos, dest = _md_link_destination(state.src, pos, state.posMax)
        if ok:
            href = _md_normalize_link(dest)
            if _md_validate_link(href):
                pos = dest_pos
            else:
                href = ""
        start = pos
        while pos < most and (_md_space(state.src[pos]) or state.src[pos] == "\n"):
            pos += 1
        title = _md_link_title(state.src, pos, state.posMax)
        if pos < most and start != pos and title.ok:
            pos = title.pos
            while pos < most and (_md_space(state.src[pos]) or state.src[pos] == "\n"):
                pos += 1
        if pos >= most or state.src[pos] != ")":
            state.pos = old
            return False
        pos += 1
    else:
        if "references" not in state.env:
            return False
        if pos < most and state.src[pos] == "[":
            start = pos + 1
            pos = _md_link_label(state, pos)
            if pos >= 0:
                label = state.src[start:pos]
                pos += 1
            else:
                pos = label_end + 1
        else:
            pos = label_end + 1
        if not label:
            label = state.src[label_start:label_end]
        ref = state.env["references"].get(_md_normalize_reference(label))
        if not ref:
            state.pos = old
            return False
        href = ref["href"]
    if not silent:  # the label's own parse is left out: the reader reads an image's label as its source
        token = state.push("image", "img", 0)
        token.attrs = {"src": href, "alt": ""}
        token.content = state.src[label_start:label_end]
    state.pos, state.posMax = pos, most
    return True


_MD_EMAIL = re.compile(r"^([a-zA-Z0-9.!#$%&\'*+\/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
                       r"(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*)$")
_MD_AUTOLINK = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.\-]{1,31}):([^<>\x00-\x20]*)$")


def _mdi_autolink(state: _MdInline, silent: bool) -> bool:
    pos = start = state.pos
    if state.src[pos] != "<":
        return False
    while True:
        pos += 1
        if pos >= state.posMax or state.src[pos] == "<":
            return False
        if state.src[pos] == ">":
            break
    url = state.src[start + 1:pos]
    for rx, full in ((_MD_AUTOLINK, url), (_MD_EMAIL, "mailto:" + url)):
        if rx.search(url) is None:
            continue
        href = _md_normalize_link(full)
        if not _md_validate_link(href):
            return False
        if not silent:
            state.push("link_open", "a", 1).attrs = {"href": href}
            state.push("text", "", 0).content = _md_normalize_link_text(url)
            state.push("link_close", "a", -1)
        state.pos += len(url) + 2
        return True
    return False


def _mdi_html(state: _MdInline, silent: bool) -> bool:
    pos, src = state.pos, state.src
    if src[pos] != "<" or pos + 2 >= state.posMax:
        return False
    ch = src[pos + 1]
    if ch not in ("!", "?", "/") and not 0x61 <= (ord(ch) | 0x20) <= 0x7A:
        return False
    if src.startswith("<!--", pos):
        if state.last(">") < pos + 4:
            return False
        if not src.startswith("<!-->", pos) and not src.startswith("<!--->", pos) and state.last("-->") < pos + 4:
            return False
    elif src.startswith("<![CDATA[", pos):
        if state.last("]]>") < pos + 9:
            return False
    elif ch == "?":
        if state.last("?>") < pos + 2:
            return False
    elif ch == "!":
        if state.last(">") < pos + 3:
            return False
    elif state.last(">") < pos + 2:
        return False
    m = _MD_HTML_TAG.match(src, pos)
    if not m:
        return False
    if not silent:
        state.push("html_inline", "", 0).content = src[pos:pos + len(m.group(0))]
    state.pos += len(m.group(0))
    return True


_MD_DIGITAL = re.compile(r"&#((?:x[a-f0-9]{1,6}|[0-9]{1,7}));", re.IGNORECASE)
_MD_NAMED = re.compile(r"&([a-z][a-z0-9]{1,31});", re.IGNORECASE)


def _mdi_entity(state: _MdInline, silent: bool) -> bool:
    pos = state.pos
    if state.src[pos] != "&" or pos + 1 >= state.posMax:
        return False
    if state.src[pos + 1] == "#":
        m = _MD_DIGITAL.match(state.src, pos)
        if m:
            if not silent:
                num = m.group(1)
                code = int(num[1:], 16) if num[0].lower() == "x" else int(num, 10)
                state.push("text_special", "", 0).content = chr(code) if _md_code_ok(code) else "\ufffd"
            state.pos += len(m.group(0))
            return True
    else:
        m = _MD_NAMED.match(state.src, pos)
        if m and m.group(1) in _MD_ENTITIES:
            if not silent:
                state.push("text_special", "", 0).content = _MD_ENTITIES[m.group(1)]
            state.pos += len(m.group(0))
            return True
    return False


_MD_INLINE_RULES = (_mdi_text, _mdi_newline, _mdi_escape, _mdi_backticks, _mdi_strikethrough, _mdi_emphasis,
                    _mdi_link, _mdi_image, _mdi_autolink, _mdi_html, _mdi_entity)


def _md_skip_token(state: _MdInline) -> None:
    pos, ok = state.pos, False
    if pos in state.cache:
        state.pos = state.cache[pos]
        return
    if state.level < _MD_NESTING:
        for rule in _MD_INLINE_RULES:
            state.level += 1
            ok = rule(state, True)
            state.level -= 1
            if ok:
                break
    else:
        state.pos = state.posMax
    if not ok:
        state.pos += 1
    state.cache[pos] = state.pos


def _mdi_tokenize(state: _MdInline) -> None:
    end = state.posMax
    while state.pos < end:
        ok = False
        if state.level < _MD_NESTING:
            for rule in _MD_INLINE_RULES:
                ok = rule(state, False)
                if ok:
                    break
        if ok:
            if state.pos >= end:
                break
            continue
        state.pending += state.src[state.pos]
        state.pos += 1
    if state.pending:
        state.push_pending()


def _md_balance(delimiters: list) -> None:
    """markdown-it's processDelimiters: each closing marker finds its opener."""
    bottom: dict = {}
    head, last_token, jumps = 0, -2, []
    for closer_at, closer in enumerate(delimiters):
        jumps.append(0)
        if delimiters[head][0] != closer[0] or last_token != closer[2] - 1:
            head = closer_at
        last_token = closer[2]
        if not closer[5]:
            continue
        floors = bottom.setdefault(closer[0], [-1] * 6)
        least = floors[(3 if closer[4] else 0) + closer[1] % 3]
        opener_at = head - jumps[head] - 1
        new_least = opener_at
        while opener_at > least:
            opener = delimiters[opener_at]
            if opener[0] != closer[0]:
                opener_at -= jumps[opener_at] + 1
                continue
            if opener[4] and opener[3] < 0:
                odd = (opener[5] or closer[4]) and (opener[1] + closer[1]) % 3 == 0 and \
                    (opener[1] % 3 != 0 or closer[1] % 3 != 0)
                if not odd:
                    jump = jumps[opener_at - 1] + 1 if opener_at > 0 and not delimiters[opener_at - 1][4] else 0
                    jumps[closer_at] = closer_at - opener_at + jump
                    jumps[opener_at] = jump
                    closer[4] = False
                    opener[3] = closer_at
                    opener[5] = False
                    new_least, last_token = -1, -2
                    break
            opener_at -= jumps[opener_at] + 1
        if new_least != -1:
            floors[(3 if closer[4] else 0) + closer[1] % 3] = new_least


def _md_strike_post(state: _MdInline, delimiters: list) -> None:
    lone = []
    for start in delimiters:
        if start[0] != 0x7E or start[3] == -1:
            continue
        end = delimiters[start[3]]
        token = state.tokens[start[2]]
        token.type, token.tag, token.nesting, token.markup, token.content = "s_open", "s", 1, token.content, ""
        token = state.tokens[end[2]]
        token.type, token.tag, token.nesting, token.markup, token.content = "s_close", "s", -1, "~~", ""
        if state.tokens[end[2] - 1].type == "text" and state.tokens[end[2] - 1].content == "~":
            lone.append(end[2] - 1)
    while lone:
        i = lone.pop()
        j = i + 1
        while j < len(state.tokens) and state.tokens[j].type == "s_close":
            j += 1
        j -= 1
        if i != j:
            state.tokens[i], state.tokens[j] = state.tokens[j], state.tokens[i]


def _md_emphasis_post(state: _MdInline, delimiters: list) -> None:
    i = len(delimiters) - 1
    while i >= 0:
        start = delimiters[i]
        if start[0] not in (0x5F, 0x2A) or start[3] == -1:
            i -= 1
            continue
        end = delimiters[start[3]]
        strong = (i > 0 and delimiters[i - 1][3] == start[3] + 1 and delimiters[i - 1][0] == start[0]
                  and delimiters[i - 1][2] == start[2] - 1 and delimiters[start[3] + 1][2] == end[2] + 1)
        ch = chr(start[0])
        for at, nesting in ((start[2], 1), (end[2], -1)):
            token = state.tokens[at]
            token.type = ("strong" if strong else "em") + ("_open" if nesting > 0 else "_close")
            token.tag, token.nesting = "strong" if strong else "em", nesting
            token.markup, token.content = ch * 2 if strong else ch, ""
        if strong:
            state.tokens[delimiters[i - 1][2]].content = ""
            state.tokens[delimiters[start[3] + 1][2]].content = ""
            i -= 1
        i -= 1


def _md_inline(src: str, env: dict) -> list:
    """The inline tokens of one block's text, after markdown-it's second rules and its two joins of text."""
    state = _MdInline(src, env, [])
    _mdi_tokenize(state)
    lists = [state.delimiters] + [m for m in state.metas if m is not None]
    for delimiters in lists:
        if delimiters:
            _md_balance(delimiters)
    for delimiters in lists:
        _md_strike_post(state, delimiters)
    for delimiters in lists:
        _md_emphasis_post(state, delimiters)
    out: list = []
    for token in state.tokens:
        if token.type == "text_special":
            token.type = "text"
        if token.type == "text" and out and out[-1].type == "text":
            out[-1].content += token.content
        else:
            out.append(token)
    return out


def md_parse(text: str) -> list:
    """The block tokens of a text, each block's inline tokens its `children`: markdown-it's `parse`."""
    text = re.sub(r"\r\n?", "\n", text).replace("\0", "\ufffd")
    tokens: list = []
    env: dict = {}
    if text:
        state = _MdBlock(text, env, tokens)
        _md_tokenize(state, state.line, state.lineMax)
    for token in tokens:
        if token.type == "inline":
            token.children = _md_inline(token.content, env)
    return tokens


# ---- The reading and the carry (PD-005, R3 to R5), ported from the design's simulation, tests/roundtrip/design/:
# `units` and `file_only` are its reader.py, read here with `md_parse` above in place of markdown-it-py, and from
# `matcher` to `carry_checked` its carry.py, in the same order and under the same names, so the two can be held side
# by side; tests/test_release_b.py holds the two equal on every edit the simulation carries. Four names differ, since
# one module holds both files and the rest of the tool: the reader's SPELLED is SAID, and the carry's `marks`,
# `_write` and UNCHECKED are `lead_marks`, `_write_units` and UNCHECKED_STEP; OURS and THEIRS are the merge's above.
# What the carry does is said in the docstrings below, which are the simulation's own.

WORD = re.compile(r"[^\W_]+|\s+|[\W_]")
BOX = re.compile(r"^\[([ xX-])\](?:[ \t]+|$)")
SAID = re.compile(r"^\\\[([xX-])\\\](?:[ \t]+|$)")  # a box's state as text behind the box: a literal tick
# front matter: `---` with a line of its own text after it. Google's export puts an empty line after every
# block, so an export that starts with a rule never reads as front matter: its front part is never wider than
# what the file's front matter became in the Doc (a rule, then a heading, FM-001 raw)
FRONT = re.compile(r"\A---[ \t]*\n(?![ \t]*(?:\n|\Z))(?:.*\n)*?(?:---|\.\.\.)[ \t]*(?:\n|\Z)")
NONE = frozenset()
TAGS = {"b": "strong", "strong": "strong", "i": "em", "em": "em", "s": "s", "del": "s", "code": "code"}
TAG = re.compile(r"<(/?)(b|strong|i|em|s|del|code)>")  # the inline tags Google reads as styles
BREAK = "\n"


def _inline(node):
    """The tokens of one inline node, the file-only parts found in it, the white space each space token reads: a run
    as the file has it, a soft break as a newline (the writer's `held`); and for each space token, the styles and the
    link of the one span it stands inside, `(styles, link)` (`_import_spaces`), which no reading holds."""
    out, styles, links, only, raw, inside = [], [], [None], [], [], []

    def add(text, extra=(), lines=None):
        for m in WORD.finditer(text):
            t = m.group(0)
            if t.isspace():
                out.append((" ", NONE, None))
                inside.append((frozenset(styles + list(extra)), links[-1]))
            else:
                out.append((t, frozenset(styles + list(extra)), links[-1]))
                inside.append(None)
            raw.append((lines or text)[m.start():m.end()])

    for ch in node.children or []:
        t = ch.type
        if t == "text":
            add(ch.content)
        elif t == "code_inline":
            add(ch.content, ["code"], ch.lines)  # a line break in a code span is a soft break too (CS-001 F06)
        elif t == "softbreak":
            out.append((" ", NONE, None))
            inside.append((frozenset(styles), links[-1]))
            raw.append("\n")
        elif t == "hardbreak":
            out.append((BREAK, NONE, None))
            inside.append(None)
            raw.append(BREAK)
        elif t == "html_inline":
            only.append(ch.content)
            m = TAG.fullmatch(ch.content.lower())
            if m and not m.group(1):
                styles.append(TAGS[m.group(2)])
            elif m and TAGS[m.group(2)] in styles:
                styles.remove(TAGS[m.group(2)])
        elif t == "image":
            out.append(("￼", frozenset(["image"]), None))
            inside.append(None)
            raw.append("￼")
            add(ch.content, ["image"])
        elif t == "link_open":
            links.append(ch.attrGet("href"))
        elif t == "link_close":
            links.pop()
        elif t.endswith("_open"):
            styles.append(t[:-5])
        elif t.endswith("_close") and t[:-6] in styles:
            styles.remove(t[:-6])
    res, runs, ins = [], [], []
    for x, r, n in zip(out, raw, inside):
        if x[0] == " " and (not res or res[-1][0] in (" ", BREAK)):
            if res and res[-1][0] == " ":
                runs[-1] += r  # two runs side by side read as one space: the white space is both
                if ins[-1] != n:  # inside one span only where both are
                    ins[-1] = (frozenset(), None)
            continue
        if x[0] == BREAK and res and res[-1][0] == " ":
            res.pop()
            runs.pop()
            ins.pop()
        res.append(x)
        runs.append(r)
        ins.append(n)
    while res and res[-1][0] in (" ", BREAK):
        res.pop()
        runs.pop()
        ins.pop()
    return res, only, tuple(r for x, r in zip(res, runs) if x[0] == " "), \
        tuple(n for x, n in zip(res, ins) if x[0] == " ")


def units(text: str, front_matter: bool = True):
    """The units of a text, in order, and the text's lines; with `front_matter` False, front matter read as the
    markdown it is to Google's import (FM-001 raw: a rule, then a heading)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").removeprefix("\ufeff")
    lines = text.split("\n")
    out, skip = [], 0
    front = FRONT.match(text) if front_matter else None
    if front:
        skip = front.group(0).count("\n") if front.group(0).endswith("\n") else len(lines)
        out.append({"kind": ("front",), "map": [0, skip], "tokens": [], "only": [], "opaque": "front matter"})
        text = "\n".join(lines[skip:])
    toks = md_parse(text)
    stack, first, i = [], False, 0
    while i < len(toks):
        t, ty = toks[i], toks[i].type
        quote, depth = stack.count("blockquote"), stack.count("li")
        if ty in ("bullet_list_open", "ordered_list_open", "blockquote_open"):
            stack.append(ty[:-5])
        elif ty == "list_item_open":
            lists = [s for s in stack if s.endswith("_list")]
            stack.append("li")
            first = True
            if toks[i + 1].type == "list_item_close":  # an item with no text is a unit too: no unit is left unread
                out.append({"kind": ("item", lists[-1][:-5] if lists else "", "", quote, depth + 1),
                            "map": list(t.map), "tokens": [], "only": []})
        elif ty in ("bullet_list_close", "ordered_list_close", "blockquote_close", "list_item_close"):
            stack.pop()
        elif ty == "tr_open":
            j, cells, white, spans = i + 1, [], (), ()
            while toks[j].type != "tr_close":
                if toks[j].type == "inline":
                    tk, _, ws, sp = _inline(toks[j])
                    cells += tk + [("|", frozenset(["cell"]), None)]
                    white += ws
                    spans += sp
                j += 1
            m = list(t.map)
            if toks[i - 1].type == "thead_open":
                m[1] += 1
            out.append({"kind": ("row", "", "", quote, depth), "map": m, "tokens": cells, "only": [], "white": white,
                        "spans": spans})
            i = j
        elif ty in ("paragraph_open", "heading_open"):
            node = toks[i + 1]
            tk, only, white, spans = _inline(node)
            if ty == "heading_open":
                tk = [(x, s - {"strong"}, k) for x, s, k in tk]  # Google shows every heading in bold
                kind = ("heading", t.tag, "", quote, depth)
            elif depth and first:
                lists = [s for s in stack if s.endswith("_list")]
                box, m, said = "", BOX.match(node.content), None
                if m:
                    box = {"x": "ticked", "X": "ticked", " ": "open", "-": "resolved"}[m.group(1)]
                    lit = SAID.match(node.content[m.end():])
                    said = lit.group(1).lower() if lit else None  # words here: the carry says whose they are
                    n = k = 0
                    while k < len(tk) and n < 3:
                        n += len(tk[k][0])
                        k += 1
                    while k < len(tk) and tk[k][0] == " ":
                        k += 1
                    white = white[sum(1 for x in tk[:k] if x[0] == " "):]
                    spans = spans[len(spans) - len(white):] if white else ()
                    tk = tk[k:]
                kind = ("item", lists[-1][:-5] if lists else "", box, quote, depth)
            else:
                kind = ("para", "", "", quote, depth)
            first = False
            out.append({"kind": kind, "map": list(t.map), "tokens": tk, "only": only, "white": white, "spans": spans})
            if ty == "paragraph_open" and depth and kind[0] == "item" and kind[2] and said:
                out[-1]["said"] = said
            i += 2
        elif ty in ("fence", "code_block"):
            first = False
            body = t.content.replace("\x0b", "\n").split("\n")  # in code the Doc's U+000B is a line break
            if body and body[-1] == "":
                body = body[:-1]
            out.append({"kind": ("code", "", "", quote, depth), "map": list(t.map), "only": [],
                        "tokens": [(x, NONE, None) for x in body], "info": t.info.strip(), "fenced": ty == "fence"})
        elif ty == "hr":
            first = False
            out.append({"kind": ("rule", "", "", quote, depth), "map": list(t.map), "tokens": [], "only": []})
        elif ty == "html_block":
            first = False
            plain = re.sub(r"<!--.*?-->|<[^>]+>", "", t.content, flags=re.S).strip()
            tk, white = [], []
            for m in WORD.finditer(plain):
                x = " " if m.group(0).isspace() else m.group(0)
                if not (x == " " and tk and tk[-1][0] == " "):
                    tk.append((x, NONE, None))
                    white += [m.group(0)] if x == " " else []
                elif x == " ":
                    white[-1] += m.group(0)
            out.append({"kind": ("html", "", "", quote, depth), "map": list(t.map), "tokens": tk, "only": [t.content],
                        "white": tuple(white)})
        i += 1
    for u in out:
        if u["kind"][0] != "front":
            u["map"] = [u["map"][0] + skip, u["map"][1] + skip]
        while u["map"][1] - u["map"][0] > 1 and lines[u["map"][1] - 1].strip() == "":
            u["map"][1] -= 1
        u["src"] = lines[u["map"][0]:u["map"][1]]
        u["text"] = "".join(x[0] for x in u["tokens"])
        u["key"] = (u["kind"], tuple(u["tokens"]), u.get("info"))
    return out, lines


ONLY = [("comment", r"<!--.*?-->"), ("tag", r"</?[a-zA-Z][^>\n]*>"),
        ("title", r"\]\([^)\s]*[ \t]+(\"[^\"\n]*\"|'[^'\n]*')\)"),
        ("definition", r"(?m)^[ \t]{0,3}\[[^\]\n^][^\]\n]*\]:.*$"),
        ("resolved", r"(?m)^[ \t>]*(?:[-*+]|\d+[.)])[ \t]+\[-\]")]


def file_only(text: str, us, lines):
    """The file-only parts of a text as a list of (name, part, line): what the Doc cannot hold, so only the file does.
    A code block's content is not searched; its info string is a part, and so is the front matter."""
    code = set()
    out = []
    for u in us:
        if u["kind"][0] in ("code", "front"):
            code |= set(range(u["map"][0], u["map"][1]))
            if u["kind"][0] == "front":
                out.append(("front matter", "\n".join(u["src"]), u["map"][0]))
            elif u.get("info"):
                out.append(("info string", u["info"], u["map"][0]))
    rest = "\n".join("" if k in code else x for k, x in enumerate(lines))
    for name, rx in ONLY:
        for m in re.finditer(rx, rest, flags=re.S if name == "comment" else 0):
            out.append((name, m.group(0), rest.count("\n", 0, m.start())))
    return out


LEAD = re.compile(r"^([ \t>]*)((?:[-*+]|\d+[.)])[ \t]+)?(\[[ xX-]\][ \t]+)?(#{1,6}[ \t]+)?")
SPELLED = re.compile(r"(\[)[ xX-](\][ \t]+)\\\[[xX-]\\\][ \t]*")  # a box and a state as text behind it: a literal tick
STATES = {"x": "ticked", "-": "resolved"}
LETTER = {"ticked": "x", "resolved": "-", "open": " "}
PIECE = re.compile(r"[ \t]*\\?\n[ \t>]*|[ \t]+|[^\W_]+|[\W_]")
UNDERLINE = re.compile(r"[ >\t]*(=+|-+)[ \t]*")
NEAR = 0.6  # the share of words two units must have in common to be paired when their texts differ
TIGHT = ("item", "row")
MODES = ("words", "marks", "unit")  # how a changed unit is written: tried in this order, the check decides


UNCHECKED_STEP = "left out with a step it goes with"
REWRITTEN = "units deleted and units added side by side: which became which is not sure"


class Conflict(Exception):
    """A change, or a part of it, cannot be carried; `cause` is one of a short list, `design` says a rule of the
    design stops it before any carry is tried. `stops` are the steps not carried, `partial` the file with the
    other stretches carried, `marked` that file with each stopped stretch written as a conflict, `stretches` how
    many are stopped and how many there are; all stay empty when the whole change is stopped, which only an
    emptied body is."""

    def __init__(self, cause: str, design: bool = False):
        super().__init__(cause)
        self.cause, self.design = cause, design
        self.stops, self.partial, self.marked, self.stretches = [], None, None, (0, 0)


def matcher(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False)


def texts(tokens):
    return [t[0] for t in tokens]


def loose(u):
    """What pairing compares: the unit's words. A unit with no words is paired by what it is."""
    if u.get("opaque"):
        return ("opaque", id(u))
    return " ".join(u["text"].split()) or "<%s>" % u["kind"][0]


def near(a, b) -> bool:
    x, y = texts(a["tokens"]), texts(b["tokens"])
    return bool(x and y) and matcher(x, y).ratio() >= NEAR


def pair(F, S):
    """Which unit of the file each unit of the last export stands for: {export index: file index}, and the pairs
    that are out of order. Three passes: same words in order, near words in order inside what is left, then a unit
    whose words are there once on each side wherever it is, which is how a moved footnote text is found."""
    a, b = [loose(u) for u in F], [loose(u) for u in S]
    pairs, left = {}, []
    for tag, i1, i2, j1, j2 in matcher(a, b).get_opcodes():
        if tag == "equal":
            pairs.update({j1 + k: i1 + k for k in range(i2 - i1)})
        else:
            left.append((i1, i2, j1, j2))
    for i1, i2, j1, j2 in left:
        j = j1
        for i in range(i1, i2):
            for jj in range(j, j2):
                if not F[i].get("opaque") and near(F[i], S[jj]):
                    pairs[jj], j = i, jj + 1
                    break
    used = set(pairs.values())
    free_f = collections.defaultdict(list)
    free_s = collections.Counter(b[j] for j in range(len(S)) if j not in pairs)
    for i in range(len(F)):
        if i not in used:
            free_f[a[i]].append(i)
    moved = set()
    for j in range(len(S)):
        if j not in pairs and free_s[b[j]] == 1 and len(free_f.get(b[j], [])) == 1:
            pairs[j] = free_f[b[j]][0]
            moved.add(j)
    return pairs, moved


def bare(tokens):
    return [t for t in texts(tokens) if t not in (" ", BREAK)]


def chars(us) -> str:
    """The characters of some units' words, with no space, break or unit boundary between them."""
    return "".join("".join(bare(u["tokens"])) for u in us)


def align(S, N):
    """The Doc's change as a list of steps over units: change, delete, insert, split, join. Units that are the
    same in both exports are in no step."""
    steps = []
    a, b = [u["key"] for u in S], [u["key"] for u in N]
    for tag, i1, i2, j1, j2 in matcher(a, b).get_opcodes():
        if tag == "equal":
            continue
        ta, tb = [loose(u) for u in S[i1:i2]], [loose(u) for u in N[j1:j2]]
        for t2, x1, x2, y1, y2 in matcher(ta, tb).get_opcodes():
            if t2 == "equal":
                steps += [("change", i1 + x1 + k, j1 + y1 + k) for k in range(x2 - x1)]
            else:
                steps += _inner(S, N, i1 + x1, i1 + x2, j1 + y1, j1 + y2)
    return steps


def stretches(S, N, steps):
    """For each step the stretch it is in, and each stretch as its units' places: (old from, to, new from, to)."""
    a, b = [u["key"] for u in S], [u["key"] for u in N]
    spans = [op[1:] for op in matcher(a, b).get_opcodes() if op[0] != "equal"]
    of = []
    for step, i, j in steps:
        of.append(next(k for k, (i1, i2, j1, j2) in enumerate(spans)
                       if (j1 <= i < j2 if step == "insert" else i1 <= i < i2)))
    return of, spans


def _inner(S, N, i1, i2, j1, j2):
    ni, nj = i2 - i1, j2 - j1
    if ni == 1 and nj == 2 and chars(S[i1:i2]) == chars(N[j1:j2]):
        return [("split", i1, j1)]
    if ni == 2 and nj == 1 and chars(S[i1:i2]) == chars(N[j1:j2]):
        return [("join", i1, j1)]
    if ni == nj == 1:
        return [("change", i1, j1)]  # one old unit against one new unit is a change, whatever their words
    hits, j = [], j1
    for i in range(i1, i2):
        hit = next((jj for jj in range(j, j2) if near(S[i], N[jj])), None)
        if hit is not None:
            hits.append((i, hit))
            j = hit + 1
    steps, i, j = [], i1, j1
    for a, b in hits + [(i2, j2)]:
        steps += _run(S, N, i, a, j, b)
        if a < i2:
            steps.append(("change", a, b))
        i, j = a + 1, b + 1
    return steps


def _run(S, N, i1, i2, j1, j2):
    """Old units and new units between two pairs, no two of them near: the old ones are deleted and the new ones
    added. But code blocks, as many new as old among them, are each a change, in order: a code block's tokens are
    its lines, so one whose only line changed is near nothing, and deleted and added again it would lose the
    file's own fence and info string."""
    old = [i for i in range(i1, i2) if S[i]["kind"][0] == "code"]
    new = [j for j in range(j1, j2) if N[j]["kind"][0] == "code"]
    same = dict(zip(old, new)) if len(old) == len(new) else {}
    steps = [("change", i, same[i]) if i in same else ("delete", i, None) for i in range(i1, i2)]
    for j in range(j1, j2):
        if j not in same.values():  # after the old unit of the nearest code block before it, else before the run
            before = [i for i, jj in same.items() if jj < j]
            steps.append(("insert", j, before[-1] if before else i1 - 1 if same else i2 - 1))
    return steps


def source_map(u, start: int = 0):
    """The unit's text and, for each token, where it sits in that text, or None where the place is not found."""
    s = "\n".join(u["src"])
    pieces = [(m.group(0), m.start(), m.end()) for m in PIECE.finditer(s, start)]
    a = [" " if x in (" ", BREAK) else x for x in texts(u["tokens"])]
    b = [" " if x[0].isspace() or "\n" in x[0] else x[0] for x in pieces]
    where = [None] * len(a)
    for i, j, n in matcher(a, b).get_matching_blocks():
        for k in range(n):
            where[i + k] = (pieces[j + k][1], pieces[j + k][2])
    return s, where


def body_start(u) -> int:
    return 0 if u["kind"][0] in ("row", "code", "html", "rule", "front") else LEAD.match(u["src"][0]).end()


def expect(f, s, n):
    """The reading the file's unit must have after the change, and where each part of the change falls in it.
    Each part of the change is the difference between the two exports; a style or a target the Doc did not change
    stays the file's, so a relative link target that Google rewrote is not carried back."""
    ft, st, nt = f["tokens"], s["tokens"], n["tokens"]
    to_f = {}
    for i, j, k in matcher(texts(st), texts(ft)).get_matching_blocks():
        to_f.update({i + d: j + d for d in range(k)})
    out, placed = list(ft), []
    for tag, i1, i2, j1, j2 in reversed(matcher(st, nt).get_opcodes()):
        if tag == "equal":
            continue
        if any(i not in to_f for i in range(i1, i2)):
            raise Conflict("the file and the Doc differed where the Doc changed")
        if i2 > i1:
            k1, k2 = to_f[i1], to_f[i2 - 1] + 1
            if k2 - k1 != i2 - i1:
                raise Conflict("the file and the Doc differed where the Doc changed")
        elif i1 - 1 in to_f:
            k1 = k2 = to_f[i1 - 1] + 1
        elif i1 in to_f:
            k1 = k2 = to_f[i1]
        elif not st and not ft:
            k1 = k2 = 0
        else:
            raise Conflict("the file and the Doc differed where the Doc changed")
        same = texts(st[i1:i2]) == texts(nt[j1:j2])
        beside = {}
        for i in range(max(i1 - 1, 0), min(i2 + 1, len(st))):
            if i in to_f:
                beside.setdefault(st[i][1:], ft[to_f[i]][1:])
        new = []
        for d, x in enumerate(nt[j1:j2]):
            if x[0] in (" ", BREAK):
                new.append(x)
            elif same:
                was, mine = st[i1 + d], ft[k1 + d]
                new.append((x[0], (mine[1] - (was[1] - x[1])) | (x[1] - was[1]), mine[2] if was[2] == x[2] else x[2]))
            else:
                new.append((x[0],) + beside.get(x[1:], x[1:]))
        out[k1:k2] = new
        placed.append((k1, k2, j1, j2))
    return out, placed


def kind_after(f, s, n):
    """The kind the file's unit must have: its own, changed as the Doc changed its unit's kind."""
    if s["kind"] == n["kind"]:
        return f["kind"]
    if s["kind"][0] != n["kind"][0]:
        return n["kind"]
    return n["kind"][:3] + tuple(f["kind"][k] + n["kind"][k] - s["kind"][k] for k in (3, 4))


def lead_marks(lead) -> str:
    """The marker, box and hashes of a line's opening."""
    return "".join(lead.group(k) or "" for k in (2, 3, 4))


def _spelled(u, state):
    """A unit of an export that shows a box's state as text, read as the tool's literal: a box in `state`, the
    text no word of it, and its first line the line the file would hold."""
    tk, n, k = u["tokens"], 0, 0
    while k < len(tk) and n < 3:
        n += len(tk[k][0])
        k += 1
    while k < len(tk) and tk[k][0] == " ":
        k += 1
    first = SPELLED.sub(lambda m: m.group(1) + LETTER[state] + m.group(2), u["src"][0], count=1)
    v = dict(u, kind=u["kind"][:2] + (state,) + u["kind"][3:], tokens=tk[k:], src=[first] + u["src"][1:],
             stale=u["kind"][2] == "ticked" or STATES[u["said"]] != state)
    v["text"] = "".join(x[0] for x in v["tokens"])
    v["key"] = (v["kind"], tuple(v["tokens"]), v.get("info"))
    return v


def resolve(F, S, N):
    """Whose words `\\[x\\]` and `\\[-\\]` behind a box are. Nothing in the Doc tells the tool's literal form
    from a person's own text, so the Doc is not read alone: in the last export it is the tool's literal only
    where the file holds a task line with the same words in that state, and holds no unit with the text itself.
    The new export's unit that such a unit became is then read by what changed since: the box and the text are two
    signs of one state, and the sign that changed wins; where neither changed the state is the same. Anywhere else
    the characters are words, a person's, and are carried as words."""
    held, plain = collections.defaultdict(set), {loose(u) for u in F}
    for u in F:
        if u["kind"][0] == "item" and u["kind"][2]:
            held[loose(u)].add(u["kind"][2])
    lit = {}
    for i, u in enumerate(S):
        if u.get("said") and loose(u) not in plain:
            state = "ticked" if u["kind"][2] == "ticked" else STATES[u["said"]]
            if state in held.get(loose(_spelled(u, state)), ()):
                lit[i] = state
    if not lit:
        return S, N
    to = {}
    for tag, i1, i2, j1, j2 in matcher([u["key"] for u in S], [u["key"] for u in N]).get_opcodes():
        if tag == "equal":
            to.update({i1 + k: j1 + k for k in range(i2 - i1)})
    to.update({i: j for step, i, j in align(S, N) if step == "change"})
    free = [j for j in range(len(N)) if j not in to.values()]
    for i in lit:  # a unit written again elsewhere, the same in every word
        j = next((j for j in free if N[j]["key"] == S[i]["key"]), None) if i not in to else None
        if j is not None:
            to[i] = j
            free.remove(j)
    S, N = list(S), list(N)
    for i, state in lit.items():
        s, n = S[i], N[to[i]] if i in to else None
        S[i] = _spelled(s, state)
        if n is None or not n.get("said") or n["kind"][:1] != ("item",):
            continue
        if n["kind"][2] != s["kind"][2]:  # the box was ticked or unticked: the box says the state
            state = n["kind"][2]
        elif n["said"] != s["said"]:  # the text was changed: the text says it
            state = STATES[n["said"]]
        N[to[i]] = _spelled(n, state)
    return S, N


def stale(file_text: str, last: str, new: str):
    """The task lines of the new export, as exported, whose text for a state is the tool's and no longer says
    what the box is, or says it beside a real tick: the tool takes that text out of the Doc, the one write it
    makes with no change in the file."""
    S, N = resolve(units(file_text)[0], units(last)[0], units(new)[0])
    plain = units(new)[0]
    return [plain[j]["src"][0] for j, u in enumerate(N) if u.get("stale")]


def lead_after(f, s, n):
    """The opening of the unit's first line: the file's own, or the Doc's new one where the Doc changed the unit's
    kind. The Doc's new quote marks and indent are taken only where the file's were the Doc's before."""
    fl, sl, nl = (LEAD.match(u["src"][0]) for u in (f, s, n))
    if s["kind"] == n["kind"]:
        return fl.group(0)
    pre = nl.group(1) if sl.group(1) == fl.group(1) or s["kind"][0] != n["kind"][0] else fl.group(1)
    if f["kind"][:2] == n["kind"][:2] == ("item", "bullet") and fl.group(2) and nl.group(2):  # a bullet item's
        return pre + fl.group(2) + lead_marks(nl)[len(nl.group(2)):]  # level or box changed: the file's bullet stays
    return pre + lead_marks(nl)


def code_parts(u):
    src = u["src"]
    if not u.get("fenced"):
        return [], list(src), []
    o = re.match(r"[ >\t]*(?:(?:[-*+]|\d+[.)])[ \t]+)*(`{3,}|~{3,})", src[0])
    c = re.fullmatch(r"(?:[ \t]*>)*[ \t]*(`{3,}|~{3,})[ \t]*", src[-1]) if len(src) > 1 else None
    closed = bool(o and c and c.group(1)[0] == o.group(1)[0] and len(c.group(1)) >= len(o.group(1))
                  and len(src) - 2 == len(u["tokens"]))
    return src[:1], (src[1:-1] if closed else src[1:]), (src[-1:] if closed else [])


def change_code(f, s, n):
    """A code block's change, line by line: an unchanged line keeps the file's own line, indent and all."""
    head, body, tail = code_parts(f)
    fc, sc, nc = texts(f["tokens"]), texts(s["tokens"]), texts(n["tokens"])
    if len(body) != len(fc):
        raise Conflict("the place of the change is not found in the file's lines")
    to_f = {}
    for i, j, k in matcher(sc, fc).get_matching_blocks():
        to_f.update({i + d: j + d for d in range(k)})
    pre = [x[:len(x) - len(y)] for x, y in zip(body, fc) if y and x.endswith(y)]
    lead = pre[0] if pre else re.match(r"[ >\t]*", (head or body or [""])[0]).group(0) + ("" if head else "    ")
    new, lines = list(body), list(fc)
    for tag, x1, x2, y1, y2 in reversed(matcher(sc, nc).get_opcodes()):
        if tag == "equal":
            continue
        if x2 > x1:
            if any(i not in to_f for i in range(x1, x2)) or to_f[x2 - 1] - to_f[x1] != x2 - x1 - 1:
                raise Conflict("the file and the Doc differed where the Doc changed")
            k1, k2 = to_f[x1], to_f[x2 - 1] + 1
        elif x1 - 1 in to_f:
            k1 = k2 = to_f[x1 - 1] + 1
        elif x1 in to_f:
            k1 = k2 = to_f[x1]
        elif not sc and not fc:
            k1 = k2 = 0
        else:
            raise Conflict("the file and the Doc differed where the Doc changed")
        new[k1:k2] = [(lead + z) if z else lead.rstrip() for z in nc[y1:y2]]
        lines[k1:k2] = nc[y1:y2]
    info = f.get("info")
    if (s.get("info") or "") != (n.get("info") or ""):
        if not head:
            raise Conflict("the place of the change is not found in the file's lines")
        info = n.get("info") or ""
        head = [re.match(r"[ >\t]*(?:(?:[-*+]|\d+[.)])[ \t]+)*(?:`{3,}|~{3,})", head[0]).group(0) + info]
    return head + new + tail, {"kind": f["kind"], "tokens": [(x, frozenset(), None) for x in lines], "info": info}


ESCAPE = re.compile(r"([\\`*_\[\]<>~&])")
# What opens a block at the start of a line, where ESCAPE has not met it: a heading, a list item, a rule or an
# underline. The export writes each behind a backslash (the pilot's row 11), and so does the carry.
OPENS = re.compile(r"(?:#{1,6}|[-+]|\d{1,9}(?=[.)]))(?=[.)]?(?:[ \t]|$))|(?:[-=][ \t]*)+$")
MARKS = (("strong", "**"), ("em", "*"), ("s", "~~"))


def written(tokens, ambient, pre: str, row: bool = False, first: bool = False) -> str:
    """Markdown for a run of tokens, inside text that already has the styles and target `ambient`. `first` says
    the run opens its unit's text, so its first line too is held against what opens a block."""
    have, link = ambient
    out, k = [], 0
    while k < len(tokens):
        text, styles, target = tokens[k]
        if text == " ":
            out.append(" ")
            k += 1
            continue
        if text == BREAK:
            if row:
                raise Conflict("the change cannot be written in the file's lines")
            out.append("  \n" + pre)
            k += 1
            continue
        end = k + 1
        while end < len(tokens) and tokens[end][0] != BREAK and \
                (tokens[end][0] == " " or tokens[end][1:] == (styles, target)):
            end += 1
        while tokens[end - 1][0] == " ":
            end -= 1
        if "image" in styles or have - styles or (link is not None and target != link):
            raise Conflict("the change cannot be written in the file's lines")
        body = "".join(t[0] for t in tokens[k:end])
        if "code" in styles - have:
            tick = "``" if "`" in body else "`"
            body = tick + body + tick
        elif "code" not in styles:
            body = ESCAPE.sub(r"\\\1", body)
            if row:
                body = body.replace("|", "\\|")
        for name, mark in MARKS:
            if name in styles - have:
                body = mark + body + mark
        if target is not None and link is None:
            body = "[" + body + "](" + target + ")"
        out.append(body)
        k = end
    lines = "".join(out).split("\n")
    for k, line in enumerate(lines):
        m = OPENS.match(line, len(pre) if k else 0) if (k or first) and not row else None
        if m:  # `1.` takes the backslash before its dot, as the export writes it
            at = m.end() if line[m.start()].isdigit() else m.start()
            lines[k] = line[:at] + "\\" + line[at:]
    return "\n".join(lines)


def body_of(u):
    start = body_start(u)
    return [u["src"][0][start:]] + [re.sub(r"^[ \t>]*", "", x) for x in u["src"][1:]]


def change_unit(f, s, n, mode: str):
    """The file's unit written with the Doc's change, and the reading it must then have."""
    kinds = {f["kind"][0], s["kind"][0], n["kind"][0]}
    if kinds == {"code"}:
        return change_code(f, s, n)
    solid = {"code", "row", "rule", "front"}
    if (kinds & solid and len(kinds - {"html"}) > 1) or \
            (f["kind"][0] == "html" and (mode == "unit" or s["kind"] != n["kind"])):
        raise Conflict("the Doc changed what kind of block the unit is")
    tokens, placed = expect(f, s, n)
    want = {"kind": kind_after(f, s, n), "tokens": tokens}
    lead = lead_after(f, s, n)
    under = []
    if f["kind"][0] == "heading" and len(f["src"]) > 1 and UNDERLINE.fullmatch(f["src"][-1]):
        under = f["src"][-1:] if s["kind"] == n["kind"] else []
        f = dict(f, src=f["src"][:-1])
    start = body_start(f)
    pre = LEAD.match(f["src"][0]).group(1)
    row = f["kind"][0] == "row"
    if mode == "unit":
        if row:
            raise Conflict("the change cannot be written in the file's lines")
        lines = (lead + written(tokens, (frozenset(), None), pre, first=True)).split("\n")
    else:
        text, fm = source_map(f, start)
        ft, wide = f["tokens"], mode == "marks"
        for k1, k2, j1, j2 in placed:
            new = tokens[k1:k1 + j2 - j1]
            try:
                if k2 > k1:
                    a, b = _edge(fm, k1, k2, 0, wide, text, start), _edge(fm, k1, k2, 1, wide, text, 0)
                    inside = [t for t in ft[k1:k2] if t[0] not in (" ", BREAK)] or ft[k1:k2]
                elif k1 > 0:
                    a = b = fm[k1 - 1][1]
                    inside = ft[k1 - 1:k1] if ft[k1 - 1][0] not in (" ", BREAK) else ft[k1:k1 + 1]
                else:
                    a = b = fm[k1][0] if fm else start
                    inside = ft[k1:k1 + 1]
            except (TypeError, IndexError):
                raise Conflict("the place of the change is not found in the file's lines") from None
            ambient = (frozenset(), None)
            if not wide and inside:
                ambient = (frozenset.intersection(*[t[1] for t in inside]),
                           inside[0][2] if len({t[2] for t in inside}) == 1 else None)
            text = text[:a] + written(new, ambient, pre, row) + text[b:]
        lines = (lead + text[start:]).split("\n")
        if want["kind"][0] == "heading" and len(lines) > 1:
            lines = [" ".join(x.strip() if k else x.rstrip() for k, x in enumerate(lines))]
    return lines + under, want


def _edge(where, a: int, b: int, end: int, wide: bool, text: str, start: int) -> int:
    """Where the tokens a..b start (end 0) or end (end 1) in the text; wide takes the marks around them too."""
    if not wide:
        return where[b - 1][1] if end else where[a][0]
    if end:
        return where[b][0] if b < len(where) else len(text)
    return where[a - 1][1] if a > 0 else start


def split_unit(f, s, a, b):
    """The file's unit cut in two where the Doc cut its own: after as many of the unit's characters as the Doc's
    first half holds, which may be inside a word. Each half must then hold, word for word, the words of the Doc's
    half: a cut that does not give them is no cut."""
    to_f = {}
    for i, j, k in matcher(texts(s["tokens"]), texts(f["tokens"])).get_matching_blocks():
        to_f.update({i + d: j + d for d in range(k)})
    count, at, inside = len(chars([a])), None, 0
    for i, t in enumerate(s["tokens"]):
        if t[0] in (" ", BREAK):
            continue
        if count < len(t[0]):
            at, inside = to_f.get(i), count
            break
        count -= len(t[0])
    text, fm = source_map(f, body_start(f))
    if at is None or fm[at] is None or f["kind"][0] in ("code", "row", "html") or \
            (inside and fm[at][1] - fm[at][0] != len(f["tokens"][at][0])):
        raise Conflict("the place of the change is not found in the file's lines")
    cut = fm[at][0] + inside
    pre, nl = LEAD.match(f["src"][0]).group(1), LEAD.match(b["src"][0])
    lead = (nl.group(1) if LEAD.match(s["src"][0]).group(1) == pre else pre) + lead_marks(nl)
    if s["kind"] == b["kind"]:
        lead = LEAD.match(f["src"][0]).group(0)
    one = text[:cut].rstrip(" \t\\").rstrip("\n").rstrip().split("\n")
    two = (lead + text[cut:]).split("\n")
    word = f["tokens"][at]
    first = f["tokens"][:at] + ([(word[0][:inside],) + word[1:]] if inside else [])
    second = ([(word[0][inside:],) + word[1:]] if inside else [word]) + f["tokens"][at + 1:]
    while first and first[-1][0] in (" ", BREAK):
        first.pop()
    if bare(first) != bare(a["tokens"]) or bare(second) != bare(b["tokens"]):
        raise Conflict("the place of the change is not found in the file's lines")
    return [(one, {"kind": kind_after(f, s, a), "tokens": first}),
            (two, {"kind": kind_after(f, s, b), "tokens": second})]


def join_units(f1, f2, s1, s2, n):
    """Two units of the file made one where the Doc joined its own two."""
    if {f1["kind"][0], f2["kind"][0]} & {"code", "row", "html", "rule", "front"}:
        raise Conflict("the Doc changed what kind of block the unit is")
    between = next((x for x in (" ", BREAK) if n["text"] == s1["text"] + x + s2["text"]), "")
    between = (between, frozenset(), None)
    sep = {" ": " ", BREAK: "  \n" + LEAD.match(f1["src"][0]).group(1)}.get(between[0], "")
    tokens = f1["tokens"] + ([between] if sep else []) + f2["tokens"]
    a, b = f1["tokens"][-1:], f2["tokens"][:1]
    if not sep and a and b and a[0][0].isalnum() and b[0][0].isalnum() and a[0][1:] == b[0][1:]:
        tokens = f1["tokens"][:-1] + [(a[0][0] + b[0][0],) + a[0][1:]] + f2["tokens"][1:]  # glued into one word
    one = list(f1["src"])
    if f1["kind"][0] == "heading" and len(one) > 1 and UNDERLINE.fullmatch(one[-1]):
        raise Conflict("the place of the change is not found in the file's lines")
    rest = body_of(f2)
    lines = one[:-1] + (one[-1].rstrip() + sep + rest[0]).split("\n") + \
        [LEAD.match(f1["src"][0]).group(1) + x for x in rest[1:]]
    lines[0] = lead_after(f1, s1, n) + lines[0][LEAD.match(lines[0]).end():]
    return lines, {"kind": kind_after(f1, s1, n), "tokens": tokens}


def new_unit(n, beside):
    """The lines of a unit the Doc added. Text is written from its reading, so what only Google's export adds,
    bold over a heading, stays out of the file; behind the export's own opening, or the marker of the file's
    item beside it. A code block and a table row are the export's own lines."""
    lines = [x.rstrip() if n["kind"][0] == "item" else x for x in n["src"]]
    if n["kind"][0] in ("para", "heading", "item") and n["tokens"]:
        lead = LEAD.match(lines[0])
        try:
            lines = (lead.group(1) + lead_marks(lead) + written(n["tokens"], (frozenset(), None), lead.group(1),
                                                           first=True)).split("\n")
        except Conflict:
            pass
    if beside is not None and n["kind"][0] == beside["kind"][0] == "item" and n["kind"][1:] == beside["kind"][1:]:
        fl, nl = LEAD.match(beside["src"][0]), LEAD.match(lines[0])
        if fl.group(2) and nl.group(2) and n["kind"][1] == "bullet":
            lines[0] = fl.group(1) + fl.group(2) + lines[0][nl.end(2):]
        elif fl.group(2) and nl.group(2):  # an ordered item keeps its number and takes the file's `.` or `)`
            mark = fl.group(2).rstrip()
            lines[0] = fl.group(1) + re.match(r"\d+", nl.group(2)).group(0) + mark[-1] + fl.group(2)[len(mark):] + \
                lines[0][nl.end(2):]
    return lines


def carry(file_text: str, last: str, new: str, mode: str, only=None, why=None):
    """The file's text with the Doc's change, what the file's units must then be, and what was done. A step that
    cannot be carried, or is not among `only`, is left out and listed as a stop, and so is every step of its
    stretch; `why` holds the cause for a step left out."""
    F, flines = units(file_text)
    S, _ = units(last)
    N, _ = units(new)
    S, N = resolve(F, S, N)
    if chars(S) and not chars(N):
        raise Conflict("the Doc's body is empty", design=True)
    pairs, moved = pair(F, S)
    steps = align(S, N)
    front = bool(F) and F[0]["kind"][0] == "front"

    paired = set(pairs.values())

    def alone(fi, i) -> bool:
        """No unit beside this pair, in the file or in the Doc, is unpaired with words of its own: so neither unit
        of the pair, whose words differ, holds words of another unit."""
        for us, at, known in ((F, fi, paired), (S, i, pairs)):
            for step in (-1, 1):
                k = at + step
                while 0 <= k < len(us) and not us[k]["text"].strip():
                    k += step
                if 0 <= k < len(us) and k not in known:
                    return False
        return True

    def of(i, what, exact=False):
        if i in pairs and (not exact or loose(F[pairs[i]]) == loose(S[i]) or
                           (what == "deleted" and alone(pairs[i], i))):
            return pairs[i]
        raise Conflict("the Doc's %s unit has no unit of the file paired with it" % what)

    put, after, done, gone, info, boxes = {}, collections.defaultdict(list), [], [], set(), set()
    moves = {}  # a unit the Doc deleted in one place and added in another, the same words and kind: it moved
    for step, i, _ in steps:
        if step == "delete" and i in pairs and loose(F[pairs[i]]) == loose(S[i]):
            to = [j for st, j, _ in steps if st == "insert" and j not in moves and N[j]["key"] == S[i]["key"]]
            if to:
                moves[to[0]] = pairs[i]
    skip, stops = set(), []

    halves = {}  # a move is two steps, a delete and an insert: they are carried together or stopped together
    for k, (step, i, j) in enumerate(steps):
        fi = moves.get(i) if step == "insert" else pairs.get(i) if step == "delete" else None
        if fi is not None and fi in moves.values():
            halves.setdefault(fi, []).append(k)
    halves = {k: v for v in halves.values() if len(v) == 2 for k in v}
    if only is not None:
        only = {k for k in only if k not in halves or set(halves[k]) <= set(only)}

    def held(want, fi, i, j):
        """Where the file's unit had the words of the Doc's old unit, what is written must have the words of the
        Doc's new unit: said from the Doc's export, whatever the carry worked out for itself."""
        return dict(want, words=loose(N[j])) if loose(F[fi]) == loose(S[i]) else want

    def do(at, step, i, j):
        if at not in halves:  # a unit that only moved gained nothing
            stop_by_rule(F, S, N, pairs, front, step, i, j)
        if step == "change":
            fi = of(i, "changed")
            lines, want = change_unit(F[fi], S[i], N[j], mode)
            put[fi] = [(lines, held(want, fi, i, j))]
            if S[i].get("info") != N[j].get("info"):
                info.add(fi)
            if S[i]["kind"][2] != N[j]["kind"][2]:
                boxes.add(fi)
            done.append((step, fi, len(F[fi]["src"]), len(lines), texts(S[i]["tokens"]).count(BREAK) ==
                         texts(N[j]["tokens"]).count(BREAK) and S[i]["kind"] == N[j]["kind"] and
                         F[fi]["kind"][0] not in ("code", "row") and BREAK not in texts(F[fi]["tokens"])))
        elif step == "delete":
            fi = of(i, "deleted", True)
            put[fi] = []
            gone.append(fi)
        elif step == "split":
            fi = of(i, "split", True)
            try:
                two = split_unit(F[fi], S[i], N[j], N[j + 1]) if mode != "unit" else None
            except Conflict:
                two = None
            two = two or [_whole(F[fi], S[i], N[j + k]) for k in (0, 1)]
            put[fi] = [(lines, held(want, fi, i, j + k)) for k, (lines, want) in enumerate(two)]
        elif step == "join":
            f1, f2 = of(i, "joined", True), of(i + 1, "joined", True)
            if f2 != f1 + 1:
                raise Conflict("the Doc joined two units that are apart in the file")
            lines, want = join_units(F[f1], F[f2], S[i], S[i + 1], N[j])
            if loose(F[f2]) == loose(S[i + 1]):
                want = held(want, f1, i, j)
            put[f1], put[f2] = [(lines, want)], []
            skip.add(f2)
        else:
            k = j_anchor = None
            for k in range(j, -1, -1):
                if k in pairs:
                    j_anchor = pairs[k]
                    break
            beside = F[j_anchor] if j_anchor is not None else None
            if beside is None or beside["kind"] != N[i]["kind"]:  # the nearest of its kind before it, else after it
                beside = next((F[pairs[k]] for k in [*range(j, -1, -1), *range(j + 1, len(S))]
                               if k in pairs and F[pairs[k]]["kind"] == N[i]["kind"]), beside)
            if i in moves:  # the file's own lines go to the new place, so what only the file holds goes along
                after[j_anchor if j_anchor is not None else -1].append(
                    (list(F[moves[i]]["src"]), list(F[moves[i]]["src"])))
                return
            after[j_anchor if j_anchor is not None else -1].append((new_unit(N[i], beside), dict(N[i])))

    for k, (step, i, j) in enumerate(steps):
        try:
            if only is not None and k not in only:
                raise Conflict(*(why or {}).get(k, (UNCHECKED_STEP, False)))
            do(k, step, i, j)
        except Conflict as c:
            stops.append((k, step, i, j, c.cause, c.design))
    of, spans = stretches(S, N, steps)
    kinds, late = collections.defaultdict(set), False
    for k, (step, i, j) in enumerate(steps):
        if k not in halves:
            kinds[of[k]].add(step)
    for k, (step, i, j) in enumerate(steps):  # units deleted and units added side by side are a text written
        if {"delete", "insert"} <= kinds[of[k]] and k not in {x[0] for x in stops}:  # again: no unit is sure
            stops.append((k, step, i, j, REWRITTEN, False))
            late = True
    first = {}
    for stop in stops:
        first.setdefault(of[stop[0]], stop[4:])
    more = [k for k in range(len(steps)) if of[k] in first and k not in {x[0] for x in stops}]
    if more or late:  # a stop stops its stretch: again, without the stretch's steps
        why = {**(why or {}), **{x[0]: x[4:] for x in stops}, **{k: first[of[k]] for k in more}}
        return carry(file_text, last, new, mode, set(range(len(steps))) - set(why), why)
    text, want, origin = _write_units(F, flines, put, after, skip, front)
    return (text, want), (F, gone, info, done, chars(N), boxes, stops,
                          (S, N, pairs, origin, of, spans, steps))


def _whole(f, s, n):
    """The file's unit written whole from the Doc's new unit, in the file's frame: where a unit cannot be cut."""
    if {f["kind"][0], n["kind"][0]} & {"code", "row", "html", "rule", "front"}:
        raise Conflict("the Doc changed what kind of block the unit is")
    pre = LEAD.match(f["src"][0]).group(1)
    lead = pre + lead_marks(LEAD.match(n["src"][0]))
    kind = n["kind"] if s["kind"][0] != n["kind"][0] else n["kind"][:3] + f["kind"][3:]
    return (lead + written(n["tokens"], (frozenset(), None), pre, first=True)).split("\n"), \
        {"kind": kind, "tokens": n["tokens"]}


def _images(us) -> int:
    return sum(1 for u in us for t in u["tokens"] if t[0] == "\ufffc")


def _tight(a, b) -> bool:
    """Two units side by side with no empty line between them: list items or table rows, but not items of two lists
    of different types at one level, which are two lists."""
    return a is not None and b is not None and a[0] in TIGHT and a[0] == b[0] and \
        not (a[0] == "item" and a[1] != b[1] and a[3:] == b[3:])


def _write_units(F, flines, put, after, skip, front):
    """The file's lines again, each unit as it was or as changed, and the list of what each unit must now be.
    Lines that are in no unit stay where they are. A new block, and a unit that became another type of block, has
    an empty line on each side, except a list item or a table row beside one of its own kind; a deleted block
    takes one of its two empty lines with it."""
    out, want, pos = [], [], 0
    origin = []  # for each unit written, the file's unit it is, where it is one
    last = None  # the kind of the unit written last
    first = 1 if front else 0
    kinds = {tuple(u["src"]): u["kind"] for u in F}

    def add(lines, kind, expected):
        nonlocal last
        if out and out[-1] != "" and not _tight(last, kind) and (last is not None or out[-1].strip()):
            out.append("")
        out.extend(lines)
        want.append(expected)
        origin.append(None)
        last = kind

    for fi, u in enumerate(F):
        out.extend(flines[pos:u["map"][0]])
        if out and out[-1] == "" or u["map"][0] > pos:
            last = last if not flines[pos:u["map"][0]] else None
        if fi == first:
            for lines, n in after.get(-1, []):
                add(lines, n["kind"] if isinstance(n, dict) else kinds.get(tuple(n)), n)
            if after.get(-1) and not _tight(last, u["kind"]):
                out.append("")
                last = None
        pos = u["map"][1]
        if fi not in put:
            out.extend(u["src"])
            want.append(u["src"])
            origin.append(fi)
            last = u["kind"]
        elif put[fi]:
            for k, (lines, expected) in enumerate(put[fi]):
                if k:
                    add(lines, expected["kind"], expected)
                else:  # a unit that became another type of block is set off by an empty line, as a new one is
                    if expected["kind"][0] != u["kind"][0] and out and out[-1] != "" and \
                            not _tight(last, expected["kind"]) and (last is not None or out[-1].strip()):
                        out.append("")
                    out.extend(lines)
                    want.append(expected)
                    origin.append(fi)
                    last = expected["kind"]
        else:
            if pos < len(flines) and flines[pos] == "" and (not out or out[-1] == ""):
                pos += 1
        added = [n["kind"] if isinstance(n, dict) else kinds.get(tuple(n)) for _, n in after.get(fi, [])]
        if added and fi + 1 < len(F) and not _tight(last, added[0]) and _tight(added[-1], F[fi + 1]["kind"]) and \
                not any(x.strip() for x in flines[pos:F[fi + 1]["map"][0]]):  # units set before a list item or
            gap = flines[pos:F[fi + 1]["map"][0]]  # a row of their kind go with it: the empty lines go first, and
            out.extend(gap)  # where there are none, none is added
            pos, last = F[fi + 1]["map"][0], None if gap else added[0]
        before = last
        for lines, n in after.get(fi, []):  # a moved unit is the file's own lines, and of the kind it was
            add(lines, n["kind"] if isinstance(n, dict) else kinds.get(tuple(n)), n)
        turned = bool(put.get(fi)) and put[fi][-1][1]["kind"][0] != u["kind"][0]
        if (after.get(fi) or turned) and pos < len(flines) and flines[pos] != "":
            nxt = F[fi + 1]["kind"] if fi + 1 < len(F) and F[fi + 1]["map"][0] == pos else None
            if not _tight(last, nxt) and not (nxt and added and _tight(before, added[-1])):  # units that end on
                out.append("")  # the list before them leave it touching the next block where the file had it so
    if not F:
        for lines, n in after.get(-1, []):
            add(lines, n["kind"] if isinstance(n, dict) else kinds.get(tuple(n)), n)
    out.extend(flines[pos:])
    return "\n".join(out), want, origin


def same_reading(a, b) -> bool:
    return a["kind"] == b["kind"] and a["tokens"] == b["tokens"] and \
        (a["kind"][0] != "code" or (a.get("info") or "") == (b.get("info") or ""))


def check(file_text: str, carried: str, want, state):
    """The check on the carried file, read again. It names what failed, or returns nothing.
    1. The file's units are, one for one and in order, what they were or what the change asks for: a unit the Doc
       did not change has the lines it had, a changed or new unit has the reading the change asks for; and a
       unit that had the words of the Doc's old unit has the words of the Doc's new one, which is asked of the
       Doc's export and not of what the carry worked out.
    2. No file-only part is lost, except with a unit the Doc deleted whole, whose words are gone from the Doc
       and in whose stretch the Doc added no unit; an info string the Doc changed; or the `-` of a resolved box
       whose state the Doc changed."""
    F, gone, info, _, doc_chars, boxes = state[:6]
    S, N, pairs, _, of, _, steps = state[7]
    rewritten = {of[k] for k, x in enumerate(steps) if x[0] == "insert"} - \
        {of[k] for k, x in enumerate(steps) if k in {y[0] for y in state[6]}}
    kept = {pairs[x[1]] for k, x in enumerate(steps) if x[0] == "delete" and of[k] in rewritten and x[1] in pairs}
    after, lines = units(carried)
    if len(after) != len(want):
        return "the carried file reads as %d units where the change asks for %d" % (len(after), len(want))
    kinds, doc = {tuple(u["src"]): u["kind"] for u in F}, {fi: S[i]["kind"] for i, fi in pairs.items()}
    for u, w, fi in zip(after, want, state[7][3]):
        if isinstance(w, list):
            if u["src"] != w:
                return "a unit the Doc did not change reads differently"
            # its own kind or the Doc's, and not a level its neighbour's new indent gave it
            if u["kind"] not in ((F[fi]["kind"], doc.get(fi)) if fi is not None else (kinds.get(tuple(w), u["kind"]),)):
                return "a unit the Doc did not change reads as another kind"
        elif not same_reading(u, w):
            return "a changed unit does not read as the change asks: " + \
                ("kind" if u["kind"] != w["kind"] else "tokens")
        elif w.get("words") not in (None, loose(u)):
            return "a changed unit does not hold the words of the Doc's unit"
    had = collections.Counter(p[:2] for p in file_only(file_text, F, file_text.replace("\r\n", "\n").split("\n")))
    has = collections.Counter(p[:2] for p in file_only(carried, after, lines))
    for fi in gone:
        u = F[fi]
        if chars([u]) and chars([u]) in doc_chars or fi in kept:
            continue  # its words live on in the Doc, or its stretch was written again with new units in it: its
            # file-only parts are not the Doc's to delete
        inner, _ = units("\n".join(u["src"]))
        had -= collections.Counter(p[:2] for p in file_only("\n".join(u["src"]), inner, u["src"]))
        if u.get("info"):
            had -= collections.Counter([("info string", u["info"])])
    for fi in info:
        had -= collections.Counter([("info string", F[fi].get("info"))])
    for fi in boxes:  # the Doc changed this box's state, so the state is the Doc's and `[-]` goes
        inner, _ = units("\n".join(F[fi]["src"]))
        had -= collections.Counter(p[:2] for p in file_only("\n".join(F[fi]["src"]), inner, F[fi]["src"])
                                   if p[0] == "resolved")
    lost = had - has
    if lost:
        return "a file-only part would be lost: " + ", ".join(sorted({k[0] for k in lost}))
    return None


HTML = "an HTML block takes a change of words on one line, and nothing else"
NOTE = re.compile(r"(?<!\\)\[\^")


def _notes(us) -> int:
    return sum(len(NOTE.findall(x)) for u in us if u["kind"][0] != "code" for x in u["src"])


def stop_by_rule(F, S, N, pairs, front, step, i, j):
    """What the design's rules stop, decided on the step before any carry of it is tried: front matter's own
    text as the Doc shows it, a unit that gains an image or a footnote mark, and in an HTML block anything but a
    change of words on one line."""
    old = [] if step == "insert" else S[i:i + 2] if step == "join" else [S[i]]
    new = [N[i]] if step == "insert" else N[j:j + 2] if step == "split" else [] if step == "delete" else [N[j]]
    if front and not any(k in pairs for k in range((j if step == "insert" else i) + 1)):
        raise Conflict("front matter", design=True)  # the Doc's own showing of the front matter, and what is in it
    if _images(new) > _images(old):
        raise Conflict("an image added in the Doc", design=True)
    if _notes(new) > _notes(old):
        raise Conflict("a footnote made in the Doc", design=True)
    fi = pairs.get(i) if step != "insert" else None
    if fi is None or F[fi]["kind"][0] != "html":
        return
    if step != "change" or S[i]["kind"] != N[j]["kind"] or \
            texts(S[i]["tokens"]).count(BREAK) != texts(N[j]["tokens"]).count(BREAK) or \
            [t[1:] for t in S[i]["tokens"]] != [t[1:] for t in N[j]["tokens"]][:len(S[i]["tokens"])] and \
            len(S[i]["tokens"]) == len(N[j]["tokens"]):
        raise Conflict(HTML, design=True)


def doc_side(f, s, n):
    """The Doc's new unit as lines for the file: written from its reading, so with no escape or bold that only
    Google's export adds, and with the file's own target wherever the Doc's word had the target it has now. A
    unit that cannot be written so (code, a table row, an image) is the export's own lines."""
    if n["kind"][0] not in ("para", "heading", "item"):
        return list(n["src"])
    mine = {}
    if f is not None and s is not None:
        for i, k, size in matcher(texts(s["tokens"]), texts(f["tokens"])).get_matching_blocks():
            for d in range(size):
                if s["tokens"][i + d][2] and f["tokens"][k + d][2]:
                    mine.setdefault(s["tokens"][i + d][2], f["tokens"][k + d][2])
    lead = LEAD.match(n["src"][0])
    try:
        tokens = [(x, styles, mine.get(target, target)) for x, styles, target in n["tokens"]]
        return (lead.group(1) + lead_marks(lead) + written(tokens, (frozenset(), None), lead.group(1),
                                                      first=True)).split("\n")
    except Conflict:
        return list(n["src"])


def marked(text: str, state) -> str:
    """The carried text with each stopped stretch written as one conflict: the lines of the file's units paired
    with the stretch's old units, from the first to the last, then the stretch's new units by `doc_side`, nothing
    where the Doc deleted them. A stretch with no unit of the file paired goes after the file unit paired with
    the nearest paired Doc unit before it, around the file's unpaired units that stand there, which are the ones
    the Doc's units may be."""
    F, stops, (S, N, pairs, origin, of, spans, steps) = state[0], state[6], state[7]
    after, lines = units(text)
    at = {fi: k for k, fi in enumerate(origin) if fi is not None}
    paired = set(pairs.values())
    blocks = {}
    for g in sorted({of[x[0]] for x in stops}):
        i1, i2, j1, j2 = spans[g]
        fis = sorted(pairs[k] for k in range(i1, i2) if k in pairs)
        anchor = next((pairs[k] for k in range(i1 - 1, -1, -1) if k in pairs), None)
        if not fis:  # the file's unpaired units after the anchor
            k = anchor + 1 if anchor is not None else 1 if F and F[0]["kind"][0] == "front" else 0
            while k < len(F) and k not in paired:
                fis.append(k)
                k += 1
        fis = [k for k in range(fis[0], fis[-1] + 1) if k in at] if fis else []
        was = {j: i for step, i, j in steps if step == "change" and i in pairs}
        doc = [x for j in range(j1, j2)
               for x in doc_side(F[pairs[was[j]]] if j in was else None, S[was[j]] if j in was else None, N[j]) +
               [""]][:-1]
        if fis:
            span = (after[at[fis[0]]]["map"][0], after[at[fis[-1]]]["map"][1])
        else:
            line = after[at[anchor]]["map"][1] if anchor in at else 0
            if anchor not in at and F and F[0]["kind"][0] == "front" and 0 in at:
                line = after[at[0]]["map"][1]
            span = (line, line)
        causes = "; ".join(dict.fromkeys(x[4] for x in stops if of[x[0]] == g))
        blocks.setdefault(span, []).append((doc, causes))
    for (a, b), found in sorted(blocks.items(), reverse=True):
        block = ["<<<<<<< " + OURS] + lines[a:b]
        for doc, cause in found:
            block += ["======="] + doc
        block.append(">>>>>>> %s: %s" % (THEIRS, "; ".join(dict.fromkeys(c for _, c in found))))
        if a == b:
            block = ([""] if a and lines[a - 1].strip() else []) + block + ([""] if a < len(lines) and
                                                                           lines[a].strip() else [])
        lines[a:b] = block
    return "\n".join(lines)


def restore(file_text: str, carried: str) -> str:
    """The carried text with the file's own bytes: a line the carry did not write keeps its line end, CRLF or a
    lone CR included; a written line takes the line end most of the file's lines have; a byte order mark stays the
    file's first character; the last line ends as the file's last line ended."""
    mark = "\ufeff" if file_text.startswith("\ufeff") else ""
    raw = [x for x in re.split(r"(?<=\n)|(?<=\r)(?!\n)", file_text.removeprefix("\ufeff")) if x]
    bare_lines = [x.rstrip("\r\n") for x in raw]
    ends = collections.Counter(x[len(x.rstrip("\r\n")):] for x in raw if x.rstrip("\r\n") != x)
    usual = ends.most_common(1)[0][0] if ends else "\n"
    lines = carried.removeprefix("\ufeff").split("\n")
    final = carried.endswith("\n")
    if final:
        lines.pop()
    out = [x + usual for x in lines]
    for tag, i1, i2, j1, j2 in matcher(bare_lines, lines).get_opcodes():
        if tag == "equal":
            out[j1:j2] = raw[i1:i2]
    # the file's last line may have no line end: where a line now follows it, it gets one, or the two would be one
    out = [x if x.endswith(("\n", "\r")) else x + usual for x in out]
    if out:
        end = out[-1][len(out[-1].rstrip("\r\n")):]
        had = raw[-1][len(raw[-1].rstrip("\r\n")):] if raw else usual
        out[-1] = out[-1].rstrip("\r\n") + (had if raw else end)
    return mark + "".join(out)


def carry_checked(file_text: str, last: str, new: str):
    """The carry in the first way of writing that passes the check with every step carried. Returns the carried
    text, the way, and what was done. When no way carries every step, raises Conflict from the way that leaves
    the fewest stops: its cause is the first stop's, and it holds the stops, the file with the other stretches
    carried, and that file with the stopped stretches marked. Where the check refuses a carry of several
    stretches, the stretches that pass the check alone are carried together, and the others are stops."""
    best = None
    for mode in MODES:
        (text, want), state = carry(file_text, last, new, mode)
        bad = check(file_text, text, want, state)
        if bad is not None:
            of, alone = state[7][4], set()
            for g in sorted(set(of)) if len(set(of)) > 1 else ():
                mine = {k for k in range(len(of)) if of[k] == g}
                (t1, w1), s1 = carry(file_text, last, new, mode, mine)
                if len(s1[6]) == len(of) - len(mine) and check(file_text, t1, w1, s1) is None:
                    alone |= mine
            (text, want), state = carry(file_text, last, new, mode, alone)
            if check(file_text, text, want, state) is not None:
                (text, want), state = carry(file_text, last, new, mode, set())
            state[6][:] = [x[:4] + ((bad, False) if x[4] == UNCHECKED_STEP else x[4:]) for x in state[6]]
        if not state[6]:
            return restore(file_text, text), mode, state
        if best is None or len(state[6]) < len(best[2][6]):
            best = (text, mode, state)
    text, mode, state = best
    stops = state[6]
    c = Conflict(stops[0][4], all(x[5] for x in stops))
    c.stops = stops
    c.stretches = (len({state[7][4][x[0]] for x in stops}), len(state[7][5]))
    c.partial = restore(file_text, text)
    c.marked = restore(file_text, marked(text, state))
    raise c


# The footer (PT-031, built by PT-034, a labelled list since PT-047): at the end of both the file and the Doc, the
# label, then a `*` bullet list of three items: the time of the last sync that wrote that side, the
# file's path from the repository root as a code span, the Doc's link. The label keeps the list apart from a list
# that ends the body. Stripped from both sides before they are compared or merged, written after; `--no-footer` on a
# writing command turns it off, and the state file remembers. The label is the heading FOOTER_LABEL since PT-059,
# of level 2 where md2gdoc writes it and of the level 1 to 5 a person gave it on that side, each side keeping its own;
# before PT-059 it was the paragraph FOOTER_LABEL_OLD, still read as the footer, and written as the new heading at
# that side's next write for an edit, the md's and the gdoc's (GDOC_LEVEL), except right under a code block in the gdoc
# (`_code_last`). A state of rules 1 keeps the old label on both sides (`rules_1_label`).

FOOTER_MARK = "md2gdoc sync last change: "
FOOTER_LABEL = "Read-only Footer - DO NOT EDIT BELOW"
FOOTER_LABEL_OLD = "Read-only Footer For Sync"
FOOTER_LEVEL = 2  # the label's level where md2gdoc writes it; 0 stands for the old label, a paragraph
LABEL_PLAIN = -1  # the label's words a paragraph, no heading, as a person or Google may leave them: read, made the
# heading at that side's next write for an edit
# The label's level md2gdoc gives a gdoc's footer: 2, as the md's, since the live run's stage 9 proved the writes right
# above a heading label (PT-059); 0 would keep the old paragraph. Every whole replace sends the old label whatever this
# says (`sent_label`) and makes it the heading after (`label_plan`); right under a code block the old label stays
# (`_code_last`)
GDOC_LEVEL = 2
_LIST_START = re.compile(r"^ {0,3}(?:[-*+]|\d{1,9}[.)])[ \t]")
_BULLET = re.compile(r"^[-*+][ \t]+")


class Footer(list):
    """A footer's three lines, and its label's `level` as one side holds it: 1 to 5 the heading FOOTER_LABEL, 0 the
    paragraph FOOTER_LABEL_OLD. A plain list of three lines is a footer of FOOTER_LEVEL. Two footers are equal by
    their lines alone: a level that differs between the two sides is no change to sync (PT-059)."""

    def __init__(self, lines, level: int = FOOTER_LEVEL):
        super().__init__(lines)
        self.level = level


def footer_on(footer: list[str] | None, present: list[str] | None, default: int | None = None,
              keep: bool = False) -> list[str] | None:
    """The footer a side is written with: `footer`'s lines, its label at the level of the heading label the side
    already holds (`present`, that side's footer as read), else at `default`, FOOTER_LEVEL unless given, which
    converts the old label; with `keep`, a run that writes the side for no edit, the old label too stays as the side
    holds it. A `default` of 0, the gdoc's under GDOC_LEVEL 0, gives the paragraph label to a side that holds no
    heading label, and a heading label a person made stays, since no request makes a heading a paragraph (hole W2).
    No level is carried from one side to the other."""
    if footer is None:
        return None
    level = getattr(present, "level", FOOTER_LEVEL) if present is not None else None
    if level is not None and (1 <= level <= 5 or keep):
        return Footer(footer, level)
    return Footer(footer, FOOTER_LEVEL if default is None else default)


_FOOTER_LABEL_LINE = re.compile(r"^([*_]{0,3})" + re.escape(FOOTER_LABEL_OLD) + r"[*_]{0,3}[ \t]*$")
# The heading label as an md or an export writes it: the words, their hyphen escaped or not, in bold or not, at a
# level of 1 to 5, a closing sequence of `#` allowed
_FOOTER_WORDS = re.escape(FOOTER_LABEL).replace(r"\-", r"\\?-")
_FOOTER_HEADING_LINE = re.compile(r"^ {0,3}(#{1,5})[ \t]+[*_]{0,3}" + _FOOTER_WORDS + r"[*_]{0,3}(?:[ \t]+#+)?[ \t]*$")
_HEADING_MARKS = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]|$)")


_QUOTE_START = re.compile(r"^ {0,3}>")
_FOOTER_PLAIN_LINE = re.compile(r"^ {0,3}[*_]{0,3}" + _FOOTER_WORDS + r"[*_]{0,3}[ \t]*$")


# A line the label's words open, a heading's marks, bold or italic marks before them as Google exports them, the old
# words or the new, their hyphen escaped or not: words typed after them on the line leave it the label (D80, F80)
_FOOTER_OPENS = re.compile(r"^ {0,3}(?:#{1,5}[ \t]+)?[*_]{0,3}(?:" + _FOOTER_WORDS + "|" + re.escape(FOOTER_LABEL_OLD) +
                           ")")


def _label_opens(line: str) -> bool:
    """Whether a label's words open the line, whatever follows them (`_FOOTER_OPENS`)."""
    return bool(_FOOTER_OPENS.match(line))


def _label_alone(line: str) -> bool:
    """Whether a line is a footer's label on a line of its own: the heading or the old paragraph (`_label_level`
    without the Doc's id), or the new words alone as a paragraph (LABEL_PLAIN)."""
    return _label_level(line) is not None or bool(_FOOTER_PLAIN_LINE.match(line))


def _label_level(line: str, own: bool = False) -> int | None:
    """The level of the footer's label a line holds: 1 to 5 the heading FOOTER_LABEL, 0 the paragraph
    FOOTER_LABEL_OLD, None for any other line. With `own`, the Doc's own address under it, either label's words
    anywhere in the line, as `_footer_at` reads them there (which takes a label of level 1 to 5 alone): the new words
    at the level of the line's heading, FOOTER_LEVEL for a heading of level 6, LABEL_PLAIN where the line is no
    heading, so a word typed beside them leaves the footer the tool's (D80, F80) and a label left a paragraph is made
    the heading again at the next write;
    the old words at 0, as before PT-059."""
    if m := _FOOTER_HEADING_LINE.match(line):
        return len(m.group(1))
    if own and re.search(_FOOTER_WORDS, line):
        heading = _HEADING_MARKS.match(line)
        return (len(heading.group(1)) if len(heading.group(1)) <= 5 else FOOTER_LEVEL) if heading else LABEL_PLAIN
    if (FOOTER_LABEL_OLD in line) if own else bool(_FOOTER_LABEL_LINE.match(line)):
        return 0
    return None
_FOOTER_ITEM = re.compile(r"^ {0,3}[-*+][ \t]+(?=\S)")
_ANY_ITEM = re.compile(r"^[ \t]*(?:[-*+]|\d{1,9}[.)])(?:[ \t]+|$)")
_RULE_LINE = re.compile(r"^ {0,3}([-*_])[ \t]*(?:\1[ \t]*){2,}$")
_FENCE_OPEN = re.compile(r"^( *(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)?)(?:(`{3,})[^`]*|(~{3,}).*)$")


def _code_lines(lines: list[str]) -> set[int]:
    """The indexes of the lines the footer's rule reads as code or as an HTML comment, as a reader of markdown
    would, nearer than `_fenced_lines`, which the merge keeps for reading more as fenced: a backtick fence's info
    string holds no backtick, so a line that is one code span is no fence; a fence opens at the margin or in a list
    item, on the marker's line too, and one in a list item ends with the item, at the first line indented less; it
    closes on a line of its own character, no shorter, at most three spaces further in; one never closed runs to
    the end, as does a comment never closed."""
    inside: set[int] = set()
    fence: tuple[str, int, bool] | None = None  # its characters, its opening line's indent, whether in a list item
    item = 0  # the indent of the text of the list item the line is in, 0 outside one
    comment = False
    for i, line in enumerate(lines):
        if not i:
            line = line.removeprefix("\ufeff")
        indent = len(line) - len(line.lstrip(" "))
        if comment:
            inside.add(i)
            comment = "-->" not in line
            continue
        if fence is not None:
            if fence[2] and line.strip() and indent < fence[1]:
                fence = None  # the list item that held the fence ended
            else:
                inside.add(i)
                rest = line.strip(" \t")
                if indent <= fence[1] + 3 and rest and set(rest) == {fence[0][0]} and len(rest) >= len(fence[0]):
                    fence = None
                continue
        m = _FENCE_OPEN.match(line)
        marker = _ANY_ITEM.match(line)
        if line.strip() and indent < item and not marker:
            item = 0
        if marker and indent <= max(item, 3):
            item = marker.end()
        if m and (indent <= 3 or len(m.group(1)) > indent or (item and indent >= item)):
            held = len(m.group(1)) > indent or bool(item and indent >= item)
            fence = (m.group(2) or m.group(3), len(m.group(1)), held)
            inside.add(i)
        elif _COMMENT_OPEN.match(line):
            inside.add(i)
            comment = "-->" not in line
    return inside


def _footer_at(lines: list[str], own: str | None) -> tuple[int, int, list[str]] | None:
    """Where the tool's footer stands (PD-005, R8; the rule of PT-059's work file, "The footer's rule"), as (the
    label's line, the line after its third item, the three items' texts), or None, never an exception.

    A footer is a label line and, after it, its three items in order: three bullet lines, the first opening with the
    mark FOOTER_MARK, the third opened by a link (this gdoc's, with its id): words after the link on that line, typed
    at the gdoc's end or a paragraph joined to it, are dropped when the footer is next written, and words before it
    make the line no item. A label line holds a label's words: the heading FOOTER_LABEL of level 1 to 5, the paragraph
    FOOTER_LABEL_OLD, or the new words alone as a paragraph (`_label_alone`); with the gdoc's id (`own`), also a line
    that either label's words open and other words follow, words typed after the label on its line (D80, F80), but
    then only with its three items right under it, and those words are dropped when the footer is next written, as
    release 0.2.0 drops them. A line where other words come before the label's words is body, always, and no line of
    a quote is a label. With the gdoc's id the footer's third item holds this gdoc's link, and the
    footer may stand anywhere, inside a fenced block too (an import that took the footer into an open block), its items
    then right under the label; lines typed between the label and its first item are allowed only under a label alone
    on its line, outside code, up to the next line that holds a label's words, none of them inside code. Without the
    id the footer is a label alone and its three items right under it, after a blank line, at the margin, outside code,
    the third item holding a link, and nothing after it but list items right under its list (a task line a tool
    appends) and an image's data. Where several footers are found, the last label wins. Anything else is no footer."""
    kept = [i for i, line in enumerate(lines) if line.strip()]
    code = _code_lines(lines)

    def items(idx: list[int], strict: bool) -> list[str] | None:
        """The three items' texts at these line indexes, or None where they are not the footer's items."""
        if len(idx) != 3:
            return None
        texts = []
        for i in idx:
            m = (_FOOTER_ITEM if strict else _BULLET).match(lines[i])
            if m is None or strict and _RULE_LINE.match(lines[i]):
                return None
            texts.append(lines[i][m.end():].rstrip())
        return texts if texts[0].startswith(FOOTER_MARK.rstrip()) else None

    def quoted(i: int) -> bool:
        return bool(_QUOTE_START.match(lines[i]))

    found = None
    if own:
        link = re.compile(r"/d/" + re.escape(own) + r"(?![\w-])")
        for n, k in enumerate(kept):
            if quoted(k) or not _label_opens(lines[k]) or _label_level(lines[k], own=True) is None:
                continue
            rest = kept[n + 1:]
            tries = [[i for i in rest[:3] if i <= k + 7]]  # the items right under it
            if _label_alone(lines[k]) and k not in code:  # or after lines typed between, outside code
                stop = next((j for j, i in enumerate(rest) if i in code or
                             _label_level(lines[i], own=True) is not None), len(rest))
                tries += [rest[j:j + 3] for j in range(1, stop - 2)]
            for idx in tries:
                texts = items(idx, False)
                if texts is not None and link.search((texts[2].split() or [""])[0].replace("\\", "")):
                    found = (k, idx[-1] + 1, texts)
                    break
        if found:
            return found
    for n, k in enumerate(kept):
        if not _label_alone(lines[k]) or (k and lines[k - 1].strip()) or k in code:
            continue
        idx = kept[n + 1:n + 4]
        texts = items(idx, True)
        if texts is None or not code.isdisjoint(idx) or "http" not in (texts[2].split() or [""])[0]:
            continue
        after = [i for i in kept[n + 4:] if not _DEFINITION.match(lines[i])]  # no paragraph: an image's data
        if not after or (after[0] == idx[-1] + 1 and all(
                _ANY_ITEM.match(lines[i]) and not _RULE_LINE.match(lines[i]) and i not in code for i in after)):
            found = (k, idx[-1] + 1, texts)
    return found


def _after_footer(export: str, own: str | None = None) -> bool:
    """Whether a gdoc's export holds words after its footer (FT-562's task line appended there): the footer's block
    is then not rewritten (FT-562 F13, refused until the fourth live run's build, then written with the line left
    after the footer, and refused again since). The footer found by the gdoc's own id, `own`, where it is known, so
    that a person's paragraph or heading after it counts as a task line does (`_footer_at` without the id finds a
    footer only where list items alone follow it: the code judge of step 3, F2)."""
    lines = export.rstrip("\n").split("\n")
    at = _footer_at(lines, own)
    return at is not None and any(x.strip() for x in lines[at[1]:])


def split_footer(text: str, own: str | None = None) -> tuple[str, list[str] | None]:
    """The text without its footer, and the footer's three lines with its label's level (`Footer`), or None when
    the text holds no footer. Which
    lines are the footer is `_footer_at`'s rule, `own` the id of the Doc the text is synced with, where there is
    one; lines appended after the footer (a task line `chadkit task add` wrote) stay body, so the next write
    moves the footer back to the end, and so do lines typed between the label and its first item (PT-059).
    The blank before the footer was the footer's own: when a list item is appended right after a list, it goes with
    the footer, since a blank there makes the Doc's list loose (PT-036/syncs.out.txt); elsewhere it stays, a
    paragraph followed by a list or a paragraph wanting one."""
    lines = text.rstrip("\n").split("\n")
    at = _footer_at(lines, own)
    if at is None:
        return text, None
    start, end, footer = at
    footer = Footer(footer, _label_level(lines[start], own=True))
    items = [i for i in range(start + 1, end) if lines[i].strip()][-3:]
    between = "\n".join(lines[start + 1:items[0]]).strip("\n")  # lines typed under the label, body above it
    before, after = lines[:start], lines[end:]
    if between:
        before += ([""] if before and before[-1].strip() else []) + between.split("\n") + [""]
    if after and after[0].strip() and before and before[-1] == "":
        last = next((line for line in reversed(before) if line.strip()), "")
        if _LIST_START.match(last) and _LIST_START.match(after[0]):
            while before[-1] == "":
                before.pop()
    body = before + after
    while body and body[-1] == "":
        body.pop()
    while len(body) > 1 and body[-1] == "" and body[-2] == "":
        body.pop()
    return "\n".join(body) + "\n", footer


def with_footer(body: str, footer: list[str] | None) -> str:
    """The body with the footer after it, its label at the footer's level (`Footer`; FOOTER_LEVEL for a plain list),
    the old paragraph label for level 0."""
    if footer is None:
        return body
    items = "".join(f"* {line}\n" for line in footer)  # `*`, as the edit path's fresh bullet exports
    if not body.endswith("\n"):  # a file whose last line has no line end: the label never joins it
        body += "\n"
    level = getattr(footer, "level", FOOTER_LEVEL)
    label = FOOTER_LABEL if level == LABEL_PLAIN else "#" * level + " " + FOOTER_LABEL if level else FOOTER_LABEL_OLD
    return (body + "\n" if body.strip() else "") + label + "\n\n" + items


def _ends_in_footer(us: list[dict]) -> bool:
    """Whether a text's last four units are the footer, its label and three items of their own: a heading of
    FOOTER_LABEL, level 1 to 5, or the paragraph FOOTER_LABEL_OLD or FOOTER_LABEL (LABEL_PLAIN)."""
    us = us[-4:]
    if len(us) < 4 or [u["kind"][0] for u in us][1:] != ["item", "item", "item"]:
        return False
    words = "".join(t[0] for t in us[0]["tokens"])
    label = us[0]["kind"][0] == "para" and words in (FOOTER_LABEL_OLD, FOOTER_LABEL) or \
        us[0]["kind"][0] == "heading" and us[0]["kind"][1] in ("h1", "h2", "h3", "h4", "h5") and words == FOOTER_LABEL
    return label and "".join(t[0] for t in us[1]["tokens"]).startswith(FOOTER_MARK.rstrip())


class _Apart(NamedTuple):
    """A body and its footer, two texts the writer reads apart (`_read_apart`)."""
    body: str
    footer: list[str] | None


def _read_apart(text: str | _Apart) -> list[dict]:
    """The units the writer plans from: a text's, or a body's as the file has it and then its footer's. So a body that
    ends in an open block is planned as the check after the write and the next sync read it, open, and its footer is
    still no part of it. The text with the block closed (`to_send`) is only ever sent, never planned from."""
    if isinstance(text, str):
        return units(text)[0]
    us, lines = units(text.body)
    for u in units(with_footer("", text.footer))[0] if text.footer is not None else ():
        us.append({**u, "map": [n + len(lines) for n in u["map"]]})
    return us


_OPENS = re.compile(r"^ {0,3}(`{3,}|~{3,})")
# The line that ends each HTML block a blank line does not (CommonMark's kinds 1 to 5), by how the block opens
_HTML_ENDS = (("<!--", "-->"), ("<![CDATA[", "]]>"), ("<!", ">"), ("<?", "?>"), ("<script", "</script>"),
              ("<style", "</style>"), ("<textarea", "</textarea>"), ("<pre", "</pre>"))


def closed(body: str) -> str:
    """The body as it is sent to Google above a footer: one that ends in a code block or an HTML block nothing
    closes (a comment, `<pre>`), which would take the footer in, gets the line that closes it; any other as it is.
    The file never gets that line. Held by the reader: closed, the footer reads as units of its own, and every unit
    before the block as it did."""
    probe = Footer([FOOTER_MARK, "`x`", "https://x"], 0)  # under the label a whole replace sends (`sent_label`)
    if not any(x in body for x in ("```", "~~~", "<")) or _ends_in_footer(units(with_footer(body, probe))[0]):
        return body
    given, body = body, body.rstrip("\n") + "\n"  # blank lines above the footer are its own: no command reads them
    was = units(body)[0]
    opening = was[-1]["src"][0].lstrip().lower() if was and was[-1].get("src") else ""
    ends = [end for start, end in _HTML_ENDS if opening.startswith(start.lower())][:1]  # its own first
    marks = [m.group(1) for line in reversed(body.split("\n")) if (m := _OPENS.match(line))]
    for end in dict.fromkeys([*ends, *marks, *(end for _, end in _HTML_ENDS)]):
        text = body + end + "\n"
        now = units(with_footer(text, probe))[0]
        if _ends_in_footer(now) and len(now) == len(was) + 4 and now[len(was) - 1]["kind"] == was[-1]["kind"] and \
                [reading(u) for u in now[:len(was) - 1]] == [reading(u) for u in was[:-1]] and \
                (was[-1]["kind"][0] != "code" or reading(now[len(was) - 1]) == reading(was[-1])):
            return text
    return given


def to_send(body: str, footer: list[str] | None) -> str:
    """The text sent to Google for a file: its body, an open block at its end closed (`closed`), and its footer, its
    label the old paragraph (`sent_label`)."""
    return body if footer is None else with_footer(closed(body), sent_label(footer))


def sent_label(footer: list[str]) -> list[str]:
    """The footer as a whole replace sends it: under the old paragraph label, whatever its level (PT-059). Google's
    import of the heading label puts no empty paragraph between it and the block above it, where the writer's
    edits at the body's end are proven beside one, and after a code block puts it in the paragraph of the block's
    closing mark (CB-351), where the writer refuses a later change of the block (hole W2); the import of the old
    label holds both apart."""
    return Footer(footer, 0)


def gdoc_level(doc_footer: list[str] | None) -> int:
    """The level of the label a gdoc's footer is written with where the gdoc holds no heading label of its own
    (`footer_on`): GDOC_LEVEL; but a footer added to a gdoc that holds none goes in under the old label, by the block
    rewrite the live run's W2 proves for it, and is made the heading at the gdoc's next write for an edit (PT-059)."""
    return GDOC_LEVEL if doc_footer is not None else 0


def rules_1_label(footer: list[str] | None) -> list[str] | None:
    """The footer as a state of rules 1 writes it, to the Doc and to the md, by each of release A's paths and the
    upgrade's footer (`_at_once`): under the old paragraph label, as release A wrote it, whose edit path
    (`plan_edits`) and frozen paths are measured on that label alone (PT-059). Both sides get the heading at their
    next write for an edit after the upgrade."""
    return None if footer is None else Footer(footer, 0)


def closed_text(text: str, doc_id: str) -> str:
    """A file's text, footer and all, as it is sent to Google (`to_send`), its label the old one."""
    body, footer = split_footer(text, doc_id)
    return text if footer is None or closed(body) == body and getattr(footer, "level", FOOTER_LEVEL) == 0 else \
        to_send(body, footer)


def footer_now(md: Path, link: str) -> list[str]:
    now = datetime.datetime.now().astimezone()
    when = f"{now:%Y-%m-%d %I:%M}{now.strftime('%p').lower()} {now.tzname() or ''}".rstrip()
    return [FOOTER_MARK + when, f"`{repo_path(md)}`", link]  # a span, so a `_` in the path is never italics


def repo_path(md: Path) -> str:
    """The file's path from the repository root, so the footer reads the same in every clone; the path as given
    outside a repository."""
    full = md.resolve()
    for parent in [full.parent, *full.parent.parents]:
        if (parent / ".git").exists():
            return full.relative_to(parent).as_posix()
    return md.as_posix()


def remember(args, md: Path, key: str, value) -> None:
    """A setting a flag of this run gives, kept in the state file by `_finish` once the run ends without a refusal,
    exit 0 or 2, even where it writes nothing else, or with the refusal the setting itself makes (`edits_only`'s,
    `refused_replace`); never by a dry run, nor by any other run refused (exit 3), PD-006's among them, which leaves
    the state file as it was."""
    if state_path(md).exists() and not getattr(args, "dry_run", False):
        args.remembered = (md, {**getattr(args, "remembered", (md, {}))[1], key: value})


def footer_wanted(args, state: dict, md: Path | None = None) -> bool:
    """Whether this file carries the footer: off once `--no-footer` was given, which the state file remembers, from
    that command on even when it writes nothing else, once the command ends without a refusal (`remember`)."""
    if getattr(args, "no_footer", False) and state.get("footer", True):
        state["footer"] = False
        if md is not None:
            remember(args, md, "footer", False)
    own = state_option(state, "footer", (bool,))
    return own if own is not None else CONFIG.get("footer", "true") == "true"


def edits_only(args, state: dict, md: Path) -> bool:
    """Whether this file's Doc is written by edits alone, a whole replace refused, but a run given --replace: on once
    `--edits-only` was given, which the state file remembers once the command ends without a refusal (`remember`);
    `--replace` lifts it for one run (PT-052). Since PD-006 a state of rules 2 makes a whole replace only when a run
    is given --replace, or where `avoid_whole_replace` is false (`replace_instead`), so there `edits_only` holds back
    the take-over (`_take_over`) and that option's replace; release A's paths, a state of rules 1, refuse their whole
    replace by it (`_write`)."""
    if getattr(args, "edits_only", False) and not state.get("edits_only"):
        state["edits_only"] = True
        remember(args, md, "edits_only", True)
    own = state_option(state, "edits_only", (bool,))
    return (own if own is not None else CONFIG.get("edits_only") == "true") and not getattr(args, "replace", False)


def replace_instead(args, state: dict, md: Path) -> bool:
    """Whether, on a state of rules 2, a change written neither in place nor by its block's rewrite (PD-006's
    refusal, `refused_block`) is written by the whole replace instead, as a run given --replace writes it, and said
    (`_replace_instead`): where `avoid_whole_replace` is false, the state file's own value first, then the config
    file's, the default true refusing (PLR-20261221-03). An `edits_only` file refuses whatever this option says, and
    no other refusal is changed by it."""
    return not avoids_whole(state) and not edits_only(args, state, md)


def avoids_whole(state: dict) -> bool:
    """`avoid_whole_replace` for this file: the state file's own value, else the config file's, else true."""
    own = state_option(state, "avoid_whole_replace", (bool,))
    return own if own is not None else CONFIG.get("avoid_whole_replace", "true") == "true"


def held_back(args, state: dict, md: Path) -> str:
    """The words PD-006's refusal adds where `avoid_whole_replace` is false and `edits_only` holds its whole replace
    back (`replace_instead`), with how to lift it; else none."""
    if avoids_whole(state) or not edits_only(args, state, md):
        return ""
    return (f" avoid_whole_replace is false, but {state_path(md).name} or {CONFIG_FILE} says `edits_only`, which "
            f"holds that whole replace back; set `edits_only` to false there to let it through")


def footer_for(want: bool, *present: list[str] | None, md: Path, link: str, fresh: bool) -> list[str] | None:
    """The footer a side gets: none when off; new when a body was written (`fresh`); else the footer a side already
    has, so an in-sync run adds a missing footer without changing the other side's time. Its lines alone: the level
    of its label is the side's own, which `footer_on` gives where the side is written."""
    if not want:
        return None
    if not fresh:
        for footer in present:
            if footer is not None:
                return list(footer)
    return footer_now(md, link)


# ---- The push (PT-009, PD-001 option C'): edits to the Doc's paragraphs when it can, the whole Doc replaced when
# it cannot, and carries the comments over a replace. The rules are measured in chadkit/work/PT-009.md.

_HEADING_LINE = re.compile(r"^(#{1,6}) (.+)$")
_ITEM_LINE = re.compile(r"^((?:    )*)([-*+]|\d+[.)]) (?:\[([ xX-])\] )?(.*)$")  # `[-]`: resolved, an open box
_INTRAWORD = re.compile(r"\w")
_HOLD = re.compile(r"&#?\w+;|<[\w/!]|!\[")  # an entity, a tag or autolink, an image: not written by the edit path
_RESET = "bold,italic,strikethrough,underline,weightedFontFamily,foregroundColor,backgroundColor,link"
_LINK_COLOR = {"color": {"rgbColor": {"red": 0.06666667, "green": 0.33333334, "blue": 0.8}}}
_MONO = {"fontFamily": "Roboto Mono", "weight": 400}
_PRESETS = {"box": "BULLET_CHECKBOX", "*": "BULLET_DISC_CIRCLE_SQUARE"}
# The presets that write a whole list fresh, nested or not, by its kind and marker (chadkit/work/PT-052, probe 2);
# no preset makes a `-` or `+` bullet, whose glyph only the import sets.
_RUN_PRESETS = {("ordered", "."): "NUMBERED_DECIMAL_ALPHA_ROMAN",
                ("ordered", ")"): "NUMBERED_DECIMAL_ALPHA_ROMAN_PARENS",
                ("bullet", "*"): "BULLET_DISC_CIRCLE_SQUARE", ("box", "-"): "BULLET_CHECKBOX"}
_NO_INDENT = {"indentStart": {"magnitude": 0, "unit": "PT"}, "indentFirstLine": {"magnitude": 0, "unit": "PT"}}


def _preset(line: "Line") -> str | None:
    """The preset that creates this item fresh, as its export reads it: a box, or a bullet whose marker is `*`
    (chadkit/work/PT-009.md, f)."""
    return _PRESETS.get("*" if line.list == "bullet" and line.marker == "*" else line.list)


class Fallback(Exception):
    """The edit path cannot write this diff; the one argument names why, a word the output carries."""


class Refused(Exception):
    """The edits cannot write this diff and the file allows nothing else (`edits_only`); the argument is the
    Fallback's word."""


class Moved(Exception):
    """The Doc's export is no longer the settled read's, right before a whole replace; the argument is the
    Fallback's word."""


def _u16(s: str) -> int:
    """Length in UTF-16 code units, the unit of every Docs API index."""
    return len(s.encode("utf-16-le")) // 2


def inline(md: str) -> tuple[str, list[tuple[int, int, dict]]]:
    """A line's plain text and its styled spans, (start, end, textStyle) in characters, from the inline syntax the
    edit path writes: code spans, `**bold**`, `*italic*`, `~~struck~~`, `[text](url)` and escapes. Anything else
    raises Fallback("inline")."""
    plain: list[str] = []
    spans: list[tuple[int, int, dict]] = []
    open_: dict[str, int] = {}
    pos, n = 0, len(md)

    def at() -> int:
        return sum(len(p) for p in plain)

    while pos < n:
        c = md[pos]
        if c == "\\" and pos + 1 < n:
            plain.append(md[pos + 1])
            pos += 2
        elif c == "`":
            m = _SPAN.match(md, pos)
            if not m:
                raise Fallback("inline")
            start = at()
            plain.append(m.group(2).strip(" ") if m.group(2).strip(" ") else m.group(2))
            spans.append((start, at(), {"weightedFontFamily": _MONO}))
            pos = m.end()
        elif md.startswith(("**", "~~"), pos) or c == "*":
            tok = md[pos:pos + 2] if md.startswith(("**", "~~"), pos) else "*"
            style = {"**": "bold", "*": "italic", "~~": "strikethrough"}[tok]
            if style in open_:
                spans.append((open_.pop(style), at(), {style: True}))
            else:
                open_[style] = at()
            pos += len(tok)
        elif c == "_":
            if not (pos > 0 and _INTRAWORD.match(md[pos - 1]) and pos + 1 < n and _INTRAWORD.match(md[pos + 1])):
                raise Fallback("inline")
            plain.append(c)
            pos += 1
        elif c == "[":
            close = md.find("]", pos)
            if close > pos and close + 1 < n and md[close + 1] == "(":
                end = md.find(")", close)
                url = md[close + 2:end] if end > close else ""
                text = md[pos + 1:close]
                if not url or " " in url or any(ch in text for ch in "`*[]~\\"):
                    raise Fallback("inline")
                start = at()
                plain.append(text)
                spans.append((start, at(), {"link": {"url": url}, "underline": True, "foregroundColor": _LINK_COLOR}))
                pos = end + 1
            else:
                plain.append(c)
                pos += 1
        elif c in "&<!" and _HOLD.match(md, pos):
            raise Fallback("inline")
        else:
            plain.append(c)
            pos += 1
    if open_:
        raise Fallback("inline")
    return "".join(plain), spans


class Line:
    """One normalized line read for the edit path: its kind and the parts the Doc holds separately."""

    def __init__(self, text: str):
        self.text = text
        self.kind, self.level, self.marker, self.state, self.heading = "para", 0, "", "", 0
        body = text
        if text == "":
            self.kind = "blank"
        elif m := _HEADING_LINE.match(text):
            self.kind, self.heading, body = "heading", len(m.group(1)), m.group(2)
        elif m := _ITEM_LINE.match(text):
            self.kind, self.level, body = "item", len(m.group(1)) // 4, m.group(4)
            self.marker, self.state = m.group(2), (m.group(3) or "").lower().replace("-", " ")  # as the import
            self.list = "box" if m.group(3) is not None else "ordered" if m.group(2)[0].isdigit() else "bullet"
            if self.list == "ordered":
                self.number = int(m.group(2)[:-1])  # a list written fresh starts at 1, whatever the file says
                self.marker = m.group(2)[-1]  # the Doc numbers the items itself; only `.` against `)` matters
        elif text.startswith((" ", "\t", ">", "|", "```", "~~~", "---", "***", "<", "![", "[^", "=")):
            self.kind = "other"
        self.body = body

    @classmethod
    def block(cls, text: str) -> "Line":
        """The lines of one *sealed block*, a table, code, a quote, a rule or an image, as one line the edit path
        only compares: kind `block`, its text the lines joined."""
        line = cls("")
        line.text, line.kind, line.body = text, "block", text
        return line

    def rendered(self) -> tuple[str, list[tuple[int, int, dict]]]:
        return inline(self.body)


class Para:
    """One body paragraph of `documents.get`, with what the mapping compares."""

    def __init__(self, el: dict, lists: dict):
        p = el["paragraph"]
        self.start, self.end = el["startIndex"], el["endIndex"]
        runs = []
        for e in p["elements"]:
            if "textRun" not in e:
                raise Fallback("structure")
            r = e["textRun"]
            if any(key.startswith("suggested") and value for key, value in r.items()):  # a style change too
                raise Fallback("suggestion")  # behind push's refusal (PT-029): reached only when a suggestion
                # lands between the count's read and this one; with no Docs API the read above fails first
            runs.append(r["content"])
        self.plain = "".join(runs)[:-1]
        if "\u000b" in self.plain:
            raise Fallback("structure")
        style = p.get("paragraphStyle", {})
        named = style.get("namedStyleType", "NORMAL_TEXT")
        self.heading = int(named[-1]) if named.startswith("HEADING_") else 0
        if not self.heading and named != "NORMAL_TEXT":
            raise Fallback("structure")
        bullet = p.get("bullet")
        self.list, self.level = "", 0
        if bullet:
            self.level = bullet.get("nestingLevel", 0)
            glyph = lists[bullet["listId"]]["listProperties"]["nestingLevels"][self.level]
            kind = glyph.get("glyphType", "GLYPH_TYPE_UNSPECIFIED")
            self.list = "bullet" if glyph.get("glyphSymbol") else "box" if kind == "GLYPH_TYPE_UNSPECIFIED" \
                else "ordered"
        elif style.get("indentStart", {}).get("magnitude"):
            raise Fallback("structure")
        self.line: Line | None = None  # the normalized line this paragraph maps to

    @property
    def kind(self) -> str:
        return "item" if self.list else "heading" if self.heading else "para" if self.plain else "blank"


class Block(Para):
    """A *sealed block* of the Doc: one or more body elements in a row the mapping does not read, a table or a
    paragraph `Para` refuses (code and a quote's line breaks, a rule, an image). It holds a place in the list and
    its indexes; no request is ever planned inside it or against its edges (PT-055)."""

    def __init__(self, el: dict):
        self.start, self.end = el["startIndex"], el["endIndex"]
        self.plain, self.heading, self.list, self.level, self.line = "", 0, "", 0, None

    @property
    def kind(self) -> str:
        return "block"


def _paragraphs(doc: dict) -> list[Para]:
    """The body's paragraphs in order, an empty one a blank line; a table, and a paragraph the mapping does not read,
    is a `Block`, those side by side one; a second section or a table of contents is a Fallback."""
    out: list[Para] = []
    for i, el in enumerate(doc["body"]["content"]):
        if "sectionBreak" in el and not i:
            continue
        para = None
        if "paragraph" in el:
            try:
                para = Para(el, doc.get("lists", {}))
            except Fallback as e:
                if e.args[0] != "structure":
                    raise
        elif "table" not in el:
            raise Fallback("structure")
        if para is None and out and out[-1].kind == "block":
            out[-1].end = el["endIndex"]
            continue
        out.append(para or Block(el))
    return out


def _lines(text: str) -> list[Line]:
    """The lines as the Doc holds them: a blank line is an empty paragraph, except the one the export writes on each
    side of a heading, which no paragraph holds. Checked for a layout the edit path can place: two prose lines in a
    row would be one paragraph, a blank between list items makes the list loose, two kinds of list side by side are
    unmeasured."""
    lines: list[Line] = []
    raws = text.rstrip("\n").split("\n")
    i = 0
    while i < len(raws):  # a fence takes its lines to the closing one, whatever they look like
        line, j = Line(raws[i]), i + 1
        if m := _FENCE.match(raws[i]):
            while j < len(raws) and not ((n := _FENCE.match(raws[j])) and n.group(1)[0] == m.group(1)[0]
                                         and len(n.group(1)) >= len(m.group(1)) and not n.group(2).strip()):
                j += 1
            j = min(j + 1, len(raws))
        if line.kind != "other":
            lines.append(line)
        elif lines and lines[-1].kind == "block":
            lines[-1] = Line.block(lines[-1].text + "\n" + "\n".join(raws[i:j]))
        else:
            lines.append(Line.block("\n".join(raws[i:j])))
        i = j
    out: list[Line] = []
    for i, line in enumerate(lines):
        if line.kind == "blank" and ((i and lines[i - 1].kind == "heading")
                                     or (i + 1 < len(lines) and lines[i + 1].kind == "heading")):
            continue
        out.append(line)
    for prev, line in zip(out, out[1:]):
        if line.kind == "para" and prev.kind in ("para", "item", "block"):
            raise Fallback("layout")  # under a table or a quote with no blank, a reader takes the line into it
        if line.kind == "item" and prev.kind == "item" and prev.list != line.list and line.level == prev.level:
            raise Fallback("layout")
    for a, b, c in zip(out, out[1:], out[2:]):
        if b.kind == "blank" and a.kind == c.kind == "item":
            raise Fallback("blank")
    return out


_DEFINITION = re.compile(r"^\[image\d+\]: <")  # as the export writes an image's data, and nothing a person does


def _definitions(text: str) -> tuple[str, str]:
    """The text without the link reference definitions that end it, and those lines: the export writes an image's
    data there, after everything, and no paragraph of the Doc holds it."""
    lines = text.rstrip("\n").split("\n")
    n = len(lines)
    while n and (_DEFINITION.match(lines[n - 1]) or (lines[n - 1] == "" and n < len(lines))):
        n -= 1
    return "\n".join(lines[:n]) + "\n", "\n".join(lines[n:])


def _blocks(text: str) -> int:
    """How many sealed blocks the text holds, read as `_lines` reads them but with no layout refused."""
    count, fence, inside = 0, None, False
    for raw in text.rstrip("\n").split("\n"):
        m = _FENCE.match(raw)
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence = None
            continue
        if m:
            fence = m.group(1)
        other = Line(raw).kind == "other"
        count += other and not inside
        inside = other
    return count


def _slide(paras: list[Para], old: list[Line], new: list[Line], i1: int, i2: int, j1: int, j2: int) -> tuple:
    """The same change placed one line away from a sealed block where the diff could have put it either way: lines
    removed that end at a block, or lines added that start at one, with a blank line at each end of the stretch,
    as a paragraph and its blank line are. The text that results is the same; the request no longer meets the block."""
    if j1 == j2 and i2 < len(paras) and paras[i2].kind == "block":  # removed, up to a block: take the blank before
        if i1 and paras[i1 - 1].kind != "block" and old[i1 - 1].text == old[i2 - 1].text:
            i1, i2, j1, j2 = i1 - 1, i2 - 1, j1 - 1, j2 - 1
    elif j1 == j2 and i1 and paras[i1 - 1].kind == "block":  # removed, from a block on: take the blank after
        if i2 < len(old) and paras[i2].kind != "block" and old[i1].text == old[i2].text:
            i1, i2, j1, j2 = i1 + 1, i2 + 1, j1 + 1, j2 + 1
    elif i1 == i2 and i1 and paras[i1 - 1].kind == "block":  # added right after a block: after the blank instead
        if i1 < len(old) and paras[i1].kind != "block" and new[j1].text == old[i1].text:
            i1, i2, j1, j2 = i1 + 1, i2 + 1, j1 + 1, j2 + 1
    return i1, i2, j1, j2


def _slid(paras: list[Para], old: list[Line], new: list[Line], ops: list[tuple]) -> list[tuple]:
    """The diff's opcodes with each changed stretch placed by `_slide`, and the equal stretches between them drawn
    again, so everything that reads the opcodes afterwards, the list rewrite's unchanged neighbours among it, sees
    the one placement."""
    out: list[tuple] = []
    pi = pj = 0
    for tag, *span in ops:
        if tag == "equal":
            continue
        i1, i2, j1, j2 = _slide(paras, old, new, *span)
        if i1 > pi:
            out.append(("equal", pi, i1, pj, j1))
        out.append((tag, i1, i2, j1, j2))
        pi, pj = i2, j2
    if pi < len(old):
        out.append(("equal", pi, len(old), pj, len(new)))
    return out


def _clear_of_blocks(paras: list[Para], old: list[Line], new: list[Line], i1: int, i2: int, j1: int, j2: int) -> None:
    """A changed stretch the edits may write beside a sealed block: no block in it on either side, and where
    paragraphs are added or removed, none at the edge the request would be placed against. A block before an
    insertion's anchor or on either side of a deletion is a Fallback, those requests being unmeasured there."""
    if any(line.kind == "block" for line in old[i1:i2] + new[j1:j2]):
        raise Fallback("structure")
    pairs = min(i2 - i1, j2 - j1)
    before = paras[i1 + pairs - 1].kind == "block" if i1 + pairs else False
    after = i2 < len(paras) and paras[i2].kind == "block"
    if (j2 - j1 > pairs and (before or (not i1 + pairs and after))) or (i2 - i1 > pairs and (before or after)):
        raise Fallback("structure")


def _check(para: Para, line: Line) -> None:
    """The paragraph holds this line: same kind, level, heading and plain text, else the mapping is off. A sealed
    block is matched by its place alone, between paragraphs that do hold their lines."""
    if "block" in (para.kind, line.kind):
        if para.kind != line.kind:
            raise Fallback("mapping")
        return
    if (para.kind, para.level, para.heading) != (line.kind, line.level, line.heading):
        raise Fallback("mapping")
    if line.kind == "item" and para.list != line.list:
        raise Fallback("mapping")
    if para.plain != line.rendered()[0]:
        raise Fallback("mapping")


def _styles(start: int, plain: str, spans: list[tuple[int, int, dict]]) -> list[dict]:
    """Reset every text style over the paragraph's text, then set each span's; indexes from `start`."""
    if not plain:
        return []
    out = [{"updateTextStyle": {"range": {"startIndex": start, "endIndex": start + _u16(plain)}, "textStyle": {},
                                "fields": _RESET}}]
    for a, b, style in spans:
        if b > a:
            out.append({"updateTextStyle": {"range": {"startIndex": start + _u16(plain[:a]),
                                                      "endIndex": start + _u16(plain[:b])},
                                            "textStyle": style, "fields": ",".join(style)}})
    return out


def _named(start: int, end: int, heading: int) -> dict:
    return {"updateParagraphStyle": {"range": {"startIndex": start, "endIndex": end},
                                     "paragraphStyle": {"namedStyleType": f"HEADING_{heading}" if heading
                                                        else "NORMAL_TEXT"}, "fields": "namedStyleType"}}


def _edit(para: Para, line: Line) -> list[dict]:
    """Rewrite one paragraph to hold `line`: the smallest text change, every style set again, the kind fixed up."""
    old = para.line
    assert old is not None
    if line.kind == "item":
        if old.kind != "item" or (old.list, old.level, old.marker) != (line.list, line.level, line.marker):
            raise Fallback("list")
        if old.state != line.state:
            raise Fallback("tick")
    elif old.kind == "item" and line.kind == "heading":
        raise Fallback("list")
    elif old.level:
        raise Fallback("nesting")  # a nested item's bullet removed leaves its indent (PT-052, probe 2, E)
    plain, spans = line.rendered()
    before = para.plain
    i = 0
    while i < min(len(before), len(plain)) and before[i] == plain[i]:
        i += 1
    j = 0
    while j < min(len(before), len(plain)) - i and before[-1 - j] == plain[-1 - j]:
        j += 1
    reqs: list[dict] = []
    at = para.start + _u16(before[:i])
    if before[i:len(before) - j]:
        reqs.append({"deleteContentRange": {"range": {"startIndex": at,
                                                      "endIndex": at + _u16(before[i:len(before) - j])}}})
    if plain[i:len(plain) - j]:
        reqs.append({"insertText": {"location": {"index": at}, "text": plain[i:len(plain) - j]}})
    end = para.start + _u16(plain) + 1
    if line.kind != "item":
        if old.kind == "item":
            reqs.append({"deleteParagraphBullets": {"range": {"startIndex": para.start, "endIndex": end}}})
        if old.heading != line.heading or old.kind == "item":
            reqs.append(_named(para.start, end, line.heading))
    reqs.extend(_styles(para.start, plain, spans))  # last: a named style set after the spans clears them (probe 4)
    return reqs


def _unindent(start: int, end: int) -> dict:
    return {"updateParagraphStyle": {"range": {"startIndex": start, "endIndex": end}, "paragraphStyle": _NO_INDENT,
                                     "fields": "indentStart,indentFirstLine"}}


def _run_preset(run: list[Line]) -> str:
    """The preset that writes these items as one fresh list, or a Fallback: one kind and marker throughout, a kind
    a preset makes, no ticked box (no request ticks one), the first item at the margin and numbered 1 (no request
    sets a start number), no level skipped."""
    first = run[0]
    if any(line.state == "x" for line in run):
        raise Fallback("tick")
    preset = _RUN_PRESETS.get((first.list, first.marker))
    if (not preset or first.level or (first.list == "ordered" and first.number != 1)
            or any((line.list, line.marker) != (first.list, first.marker) for line in run)
            or any(b.level > a.level + 1 for a, b in zip(run, run[1:]))):
        raise Fallback("list")
    return preset


def _fresh_run(run: list[Line], at: int, after: bool) -> list[dict]:
    """A whole list written fresh at `at`; the caller sees that no list item is on either side. Its lines go in one
    insert, each led by one tab per level, styled while the tabs are still text, then one bullet request over them,
    which reads the tabs as levels and removes them (PT-052, probe 2)."""
    preset = _run_preset(run)
    texts = [line.rendered() for line in run]
    block = ["\t" * line.level + plain for line, (plain, _) in zip(run, texts)]
    start = at + 1 if after else at
    reqs: list[dict] = [{"insertText": {"location": {"index": at},
                                        "text": "\n" + "\n".join(block) if after else "\n".join(block) + "\n"}}]
    end = start + sum(line.level + _u16(plain) + 1 for line, (plain, _) in zip(run, texts))
    reqs.append(_named(start, end, 0))  # before the spans: a named style set after them clears them (probe 4)
    pos = start
    for line, (plain, spans) in zip(run, texts):
        reqs.extend(_styles(pos + line.level, plain, spans))
        pos += line.level + _u16(plain) + 1
    reqs.append({"createParagraphBullets": {"range": {"startIndex": start, "endIndex": end}, "bulletPreset": preset}})
    return reqs


def _insert(lines: list[Line], at: int, after: bool, anchor: Para, beside: str = "") -> list[dict]:
    """New paragraphs beside `anchor`: after it (at its text's end) or before it (at its start). Each inherits the
    style and bullet of the paragraph at the insertion point: after the anchor that is the anchor every time, before
    it the anchor for the last line only, and for each other line the one put in just before it, which now stands
    there (PT-056, measured). So each is reset and fixed up; a list item is written only where it inherits a
    bullet of its own kind and level, or fresh from a preset, the inherited bullet of another list removed first
    only where a paragraph or heading of these lines comes before it (a footer item after a task line, the label
    between). A run of items with no item on either side, numbered or nested, is one fresh list (`_fresh_run`);
    `beside` is the kind of the paragraph on the far side of the insertion point, empty at an end of the Doc."""
    reqs: list[dict] = []
    k = len(lines) - 1
    # What the next line put in inherits from: the anchor, its kind, heading, level and line
    kind, heading, level, of = anchor.kind, anchor.heading, anchor.level, anchor.line
    while k >= 0:  # each insert at the same point, so the last line goes in first
        line = lines[k]
        if line.kind == "item":
            a = k
            while a and lines[a - 1].kind == "item":
                a -= 1
            run = lines[a:k + 1]
            prev = lines[a - 1].kind if a else anchor.kind if after else beside
            nxt = lines[k + 1].kind if k + 1 < len(lines) else beside if after else anchor.kind
            if "item" not in (prev, nxt, anchor.kind) and any(e.level or e.list == "ordered" for e in run):
                reqs.extend(_fresh_run(run, at, after))
                if not after:
                    kind, heading, level, of = "item", 0, run[0].level, run[0]
                k = a - 1
                continue
        plain, spans = line.rendered()
        inherits = kind == "item"
        if line.kind == "item":
            if (line.level or level) and not (
                    inherits and of is not None and (of.list, of.marker, level)
                    == (line.list, line.marker, line.level)):
                raise Fallback("nesting")  # a new item takes its level from the item it follows (probe 1, G)
            if line.state == "x":
                raise Fallback("tick")
            if inherits and of is not None and (of.list, of.marker) != (line.list, line.marker):
                if not _preset(line) or not any(e.kind in ("para", "heading") for e in lines[:k]):
                    raise Fallback("list")
                inherits = "replaced"
            if not inherits and not _preset(line):
                raise Fallback("list")
        start = at + 1 if after else at
        reqs.append({"insertText": {"location": {"index": at}, "text": "\n" + plain if after else plain + "\n"}})
        end = start + _u16(plain) + 1
        fresh = line.kind == "item" and inherits is not True
        if inherits and (line.kind != "item" or fresh):
            reqs.append({"deleteParagraphBullets": {"range": {"startIndex": start, "endIndex": end}}})
            if level:  # a nested item's bullet removed leaves an indent (PT-052, probe 3)
                reqs.append(_unindent(start, end))
        if heading != line.heading and (line.kind != "item" or fresh):
            reqs.append(_named(start, end, line.heading))
        reqs.extend(_styles(start, plain, spans))  # after the named style, which would clear them (probe 4)
        if fresh:
            reqs.append({"createParagraphBullets": {"range": {"startIndex": start, "endIndex": end},
                                                    "bulletPreset": _preset(line)}})
        if not after:
            kind, heading, level, of = line.kind, line.heading, line.level, line
        k -= 1
    return reqs


def _hunk(paras: list[Para], new: list[Line], i1: int, i2: int, j1: int, j2: int) -> list[dict]:
    """The requests for one changed stretch: paragraphs `i1` to `i2` become the lines `j1` to `j2`."""
    reqs: list[dict] = []
    pairs = min(i2 - i1, j2 - j1)
    if j2 - j1 > pairs:  # more new lines than paragraphs: the extras go in first, after the last paragraph kept
        extra = new[j1 + pairs:j2]
        if pairs or i1:
            anchor = paras[i1 + pairs - 1]
            reqs.extend(_insert(extra, anchor.end - 1, True, anchor, paras[i2].kind if i2 < len(paras) else ""))
        else:
            reqs.extend(_insert(extra, paras[0].start, False, paras[0]))
    elif i2 - i1 > pairs:  # paragraphs with no line left: one range, through the previous newline at the end
        first, last = paras[i1 + pairs], paras[i2 - 1]
        if last is paras[-1]:
            if first is paras[0]:
                raise Fallback("structure")
            reqs.append({"deleteContentRange": {"range": {"startIndex": paras[i1 + pairs - 1].end - 1,
                                                          "endIndex": last.end - 1}}})
        else:
            reqs.append({"deleteContentRange": {"range": {"startIndex": first.start, "endIndex": last.end}}})
    for k in reversed(range(pairs)):
        reqs.extend(_edit(paras[i1 + k], new[j1 + k]))
    return reqs


def _list_run(old: list[Line], new: list[Line], ops: list[tuple], i1: int, i2: int, e: Fallback) -> tuple:
    """Where a list the edits cannot change line by line can be written again whole (the *list rewrite*): the
    stretch `i1` to `i2` widened over the items around it, as (a, b) in the Doc's paragraphs and (c, d) in the new
    lines. The paragraph on each side must be unchanged and no item, and the new lines one list a preset writes;
    else `e`, the Fallback the line-by-line edit raised."""
    a, b = i1, i2
    while a and old[a - 1].kind == "item":
        a -= 1
    while b < len(old) and old[b].kind == "item":
        b += 1
    same = {x1 + n: y1 + n for tag, x1, x2, y1, _ in ops if tag == "equal" for n in range(x2 - x1)}
    if a == b or a - 1 not in same or b not in same or "block" in (old[a - 1].kind, old[b].kind):
        raise e
    c, d = same[a - 1] + 1, same[b]
    if c >= d or any(line.kind != "item" for line in new[c:d]):
        raise e
    try:
        _run_preset(new[c:d])
    except Fallback:
        raise e from None
    return a, b, c, d


def plan_edits(doc: dict, old_text: str, new_text: str) -> list[dict]:
    """The batchUpdate requests that turn the Doc, whose normalized export is `old_text`, into `new_text`; raises
    Fallback when the whole replace must do it. Hunks are written from the end of the Doc backwards, so no index
    moves under a later request. A list the edits cannot change line by line is written again whole where it can
    be, its paragraphs deleted and one fresh list put in their place (`_list_run`)."""
    import difflib

    paras = _paragraphs(doc)
    old_text, old_defs = _definitions(old_text)
    new_text, new_defs = _definitions(new_text)
    if old_defs != new_defs or len([p for p in paras if p.kind == "block"]) != _blocks(old_text):
        raise Fallback("structure")  # an image changed, or the Doc holds what the text shows as plain lines
    old, new = _lines(old_text), _lines(new_text)
    if len(paras) == len(old) + 1 and paras[-1].kind == "blank" and paras[-2].kind == "block":
        paras.pop()  # the empty paragraph a Doc keeps after a table that ends it, which the export does not show
    if len(paras) != len(old):
        raise Fallback("mapping")
    for para, line in zip(paras, old):
        _check(para, line)
        para.line = line
    ops = _slid(paras, old, new, difflib.SequenceMatcher(None, [l.text for l in old], [l.text for l in new],
                                                         autojunk=False).get_opcodes())
    plans: list[tuple[tuple, list[dict] | None]] = []  # per changed stretch: its requests, or None inside a run
    runs: list[tuple] = []
    for _, i1, i2, j1, j2 in (op for op in ops if op[0] != "equal"):
        _clear_of_blocks(paras, old, new, i1, i2, j1, j2)
        try:
            plans.append(((i1, i2), _hunk(paras, new, i1, i2, j1, j2)))
        except Fallback as e:
            if e.args[0] not in ("nesting", "list"):
                raise
            run = _list_run(old, new, ops, i1, i2, e)
            if run not in runs:
                runs.append(run)
            plans.append(((i1, i2), None))
    reqs: list[dict] = []
    written: list[tuple] = []
    for (i1, i2), part in reversed(plans):
        run = next((r for r in runs if r[0] <= i1 and i2 <= r[1]), None)
        if run is None:
            assert part is not None
            reqs.extend(part)
        elif run not in written:  # once, at its place among the stretches; every other stretch inside it is in it
            written.append(run)
            a, b, c, d = run
            reqs.append({"deleteContentRange": {"range": {"startIndex": paras[a].start, "endIndex": paras[b - 1].end}}})
            reqs.extend(_fresh_run(new[c:d], paras[a].start, False))
    return reqs


def _body(body: dict) -> list[tuple[int, int, str]]:
    """(start, end, text) per paragraph of the body and its tables' cells, the text as wide as the indexes: an element
    that is not a text run (an image, a rule, a footnote mark) stands in as one placeholder per index it takes."""
    out = []
    for el in _body_elements(body["content"]):
        if "paragraph" in el:
            text = "".join(e["textRun"]["content"] if "textRun" in e else "\ufffc" * (e["endIndex"] - e["startIndex"])
                           for e in el["paragraph"]["elements"])
            out.append((el["startIndex"], el["endIndex"], text))
    return out


def _body_text(paras: list[tuple]) -> str:
    """The text of `_body`'s paragraphs, a character an index from the first one's start: the indexes between two,
    which a table's rows and cells take, stand as U+0000."""
    out = ""
    for start, _, text in paras:
        out += "\0" * (start - paras[0][0] - len(out)) + text
    return out


def _top(body: dict) -> set[int]:
    """Where the body's own paragraphs start, those of its tables' cells left out."""
    return {el["startIndex"] for el in body["content"] if "paragraph" in el}


def anchored_comments(resp: dict) -> list[dict]:
    """The open comments of a `documents.get` with comments: author, content, replies, the anchored text, the plain
    text of the paragraph it starts in and its offset there, so a carry-over can find the place again; and in a
    table's `cell`, where two often read the same, how many of that text stand before it, and how many there are."""
    tab = resp["tabs"][0]["documentTab"]
    anchors = tab.get("commentAnchors", {})
    paras = _body(tab["body"])
    top = _top(tab["body"])
    out = []
    for c in resp.get("comments", []):
        if c.get("status", "OPEN") != "OPEN":
            continue
        a = anchors.get(c.get("anchorId", ""))
        r = a["ranges"][0] if a and a.get("ranges") else None
        para = next(((s, t) for s, e, t in paras if r and s <= r["startIndex"] < e), None)
        text = offset = None
        cells = [s for s, _, t in paras if s not in top and t == para[1]] if para and para[0] not in top else []
        if r and para:
            offset = r["startIndex"] - para[0]
            text = _body_text(paras)[r["startIndex"] - paras[0][0]:r["endIndex"] - paras[0][0]]
        out.append({"id": c["commentId"], "author": c["headPost"]["author"].get("displayName", "?"),
                    "content": c["headPost"]["content"], "anchored": text,
                    "para": para[1][:-1] if para else None, "offset": offset,
                    **({"cell": [cells.index(para[0]), len(cells)]} if cells else {}),
                    "replies": [(p["author"].get("displayName", "?"), p["content"]) for p in c.get("replies", [])]})
    return out


def _place(doc: dict, c: dict) -> tuple[int, int] | None:
    """Where a carried comment goes in the replaced Doc: its text at the same offset of the paragraph that held it,
    else elsewhere in that paragraph, else the one place its text occurs; None when the push changed that text, or
    where it cannot tell which of several cells that read the same is the comment's."""
    paras = _body(doc["body"])
    text = c["anchored"]
    if not text:
        return None
    cell, top = c.get("cell"), _top(doc["body"])
    same = [(s, t) for s, _, t in paras if t[:-1] == c["para"] and (s in top) == (not cell)]
    if cell:
        same = same[cell[0]:cell[0] + 1] if len(same) == cell[1] else same if len(same) == 1 else []
    for start, plain in same:
        i = c["offset"] if plain.startswith(text, c["offset"]) else plain.find(text)
        if i >= 0:
            return start + i, start + i + len(text)
    body = _body_text(paras)
    if body.count(text) == 1:
        i = body.index(text)
        return paras[0][0] + i, paras[0][0] + i + len(text)
    return None


CARRIED_NOTE = re.compile(r"\n\n\(carried over a sync; by [^\n]*\)\Z")


def _carried_note(content: str, author: str) -> str:
    """A carried comment's or reply's text with the note naming its author; one already carried keeps the note it
    has, so a run whose two whole replaces carry it twice (release A's write, then the take-over) leaves one, which
    names the person and not the token's user who wrote the first carry."""
    return content if CARRIED_NOTE.search(content) else f"{content}\n\n(carried over a sync; by {author})"


def carry_comments(d, doc_id: str, comments: list[dict], before: set[str] | None = None) -> dict:
    """After a whole replace: each comment read before it is written again at its text, its replies after it, and
    the orphan deleted; written by the token's user, who names the author. Counts for the output.

    With `before`, the ids of every comment the Doc held before the carry began, the carry may run again after one
    cut short (the take-over's, `_finish_take_over`): a comment the Doc now holds with the carried text and no id of
    `before` is the copy an earlier try wrote, so it is not written twice, nor a reply it holds; an orphan already
    deleted is not deleted again."""
    out = {"carried": 0, "unplaced": [], "undeleted": 0}
    if not comments:
        return out
    if before is not None:
        return _carry_again(d, doc_id, comments, before, out)
    doc = d.get_doc(doc_id)
    for c in comments:
        place = _place(doc, c)
        if place is None:
            out["unplaced"].append(c["anchored"] or c["content"][:40])
            continue
        new_id = d.insert_comment(doc_id, place[0], place[1], _carried_note(c["content"], c["author"]))
        for author, content in c["replies"]:
            d.reply(doc_id, new_id, _carried_note(content, author))
        try:
            d.delete_comment(doc_id, c["id"])
        except Exception:  # another user's comment: Google refuses, the orphan stays listed
            out["undeleted"] += 1
        out["carried"] += 1
    return out


def _carry_again(d, doc_id: str, comments: list[dict], before: set[str], out: dict) -> dict:
    """`carry_comments` that may follow a try cut short: see there. A copy counts only while it holds its anchor: one a
    later whole replace left without one is written again and deleted."""
    resp = d.get_doc(doc_id, comments=True)
    doc = {"body": resp["tabs"][0]["documentTab"]["body"]}
    threads = {t["commentId"]: t for t in resp.get("comments", [])}
    anchored = {c["id"] for c in anchored_comments(resp) if c["anchored"]}
    used: set[str] = set()
    for c in comments:
        note = _carried_note(c["content"], c["author"])
        mine = [i for i, t in threads.items() if i not in before and i not in used
                and t.get("headPost", {}).get("content") == note]
        copy = next((i for i in mine if i in anchored), None)
        if copy is None:
            place = _place(doc, c)
            if place is None:
                out["unplaced"].append(c["anchored"] or c["content"][:40])
                continue
            copy, has = d.insert_comment(doc_id, place[0], place[1], note), []
            for i in mine:  # a copy an earlier try wrote, left without its anchor since: the token's own, deleted
                used.add(i)
                try:
                    d.delete_comment(doc_id, i)
                except Exception:
                    out["undeleted"] += 1
        else:
            has = [r.get("content") for r in threads[copy].get("replies", [])]
        used.add(copy)
        for author, content in c["replies"]:
            reply = _carried_note(content, author)
            if reply in has:
                has.remove(reply)
                continue
            d.reply(doc_id, copy, reply)
        if c["id"] in threads:
            try:
                d.delete_comment(doc_id, c["id"])
            except Exception:  # another user's comment: Google refuses, the orphan stays listed
                out["undeleted"] += 1
        out["carried"] += 1
    return out


def docs_api_off(e: Exception) -> bool:
    """Google's 403 for a Cloud project where the Docs API is not enabled."""
    return getattr(getattr(e, "resp", None), "status", None) == 403 and any(
        word in str(e) for word in ("accessNotConfigured", "SERVICE_DISABLED", "has not been used"))


def pending_suggestions(doc: dict) -> set[str]:
    """The ids of the suggestions pending in a `documents.get`: every `suggested...` key names them, as one id (a
    list's or an inline object's `suggestedInsertionId`), a list of ids or a map keyed by id, wherever it sits (a
    run, a paragraph's style or bullet, a table cell, the document style). The markdown export cannot tell a
    suggestion from the text, so a pull must look here first."""
    ids: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key.startswith("suggested") and value:
                    if isinstance(value, str):
                        ids.add(value)
                    else:
                        ids.update(value)  # the keys of a map, the items of a list
                else:
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(doc)
    return ids


def write_doc(d, doc_id: str, old_text: str, text: str, file_text: str | None = None,
              edits_only: bool = False, doc: dict | None = None, export: str | None = None) -> dict:
    """Push `text`, the Doc's form with the change carried onto it, over a Doc whose normalized export is `old_text`: by
    edits when `plan_edits` can, else by the whole replace with the comments carried over. The replace sends
    `file_text`, the file's form through `doc_view()` as `init` sends it, when given: the Doc's form may carry the
    converter's own reshaping, a loose list's blank after every item, which sent back would keep the Doc in that shape
    for good (PT-037). With `edits_only` the replace is never made: Refused, nothing written (PT-052). Returns what
    `--json` and the prose report.

    `doc` is the `documents.get` of the settled read that gave `old_text` (PD-005, R1): the edits are planned
    against it and carry its revision, so Google refuses them when the Doc moved since. Without it the Doc is read
    here. `files.update` has no such guard, so with `export`, that read's export as Google gave it, one more export
    is read before a whole replace and must equal it: else Moved, nothing written."""
    try:
        if doc is None:
            doc = d.get_doc(doc_id)
        reqs = plan_edits(doc, old_text, normalize(text))
    except Fallback as e:
        why = e.args[0]
    except Exception as e:  # the Docs API not enabled in the Cloud project: the push as before PT-009
        if not docs_api_off(e):
            raise
        why = "docs_api"
    else:
        d.batch_update(doc_id, reqs, doc.get("revisionId"))
        return {"write": "edits", "requests": len(reqs)}
    if edits_only:
        raise Refused(why)
    if export is not None and not same_export(d.export(doc_id), export, True):  # release A's read (`taken`)
        raise Moved(why)
    comments = anchored_comments(d.get_doc(doc_id, comments=True)) if why != "docs_api" else []
    d.update(doc_id, push_form(doc_view(file_text) if file_text is not None else text))
    return {"write": "replace", "why": why, **carry_comments(d, doc_id, comments)}


# The commands. Exit codes: 0 done, 1 usage, setup or Google error, 2 a conflict, 3 refused (HELP lists each).

EXIT_OK, EXIT_ERROR, EXIT_CONFLICT, EXIT_MOVED = 0, 1, 2, 3
STATE_SUFFIX = ".gdoc.json"
SCOPES = ("drive.file", "drive")  # the short names; a scope URL is SCOPE_URL + name
SCOPE_URL = "https://www.googleapis.com/auth/"
CLIENT_FILE, TOKEN_FILE = "client_secret.json", "token.json"
# The settled read (PD-005, R1; `read_doc`), here because HELP names them:
READ_GAP = 2.0  # seconds between the two exports of one try
READ_TRIES = 5  # so at most five `documents.get` and ten exports
RETRIES = 3  # a sync of rules 2 begun again after a stale revision (PD-005, R1, the retry rule)

HELP = f"""\
Two-way sync between one or more markdown files and one native Google Doc. Either side may add, edit, or tick a
line; `sync` merges both, `push` and `pull` move one way.

A file `init` makes is synced by md2gdoc 0.2.0's way of syncing (`rules` 2 in its state file): each side is compared
with its own last text, a change made in the Doc is carried into FILE's own lines, never rewriting the rest, and
FILE's change is edited into the Doc by requests a measurement proves, else the whole Doc is replaced and the run
says why. A file last synced by md2gdoc 0.1.0 (`rules` 1), which rewrote FILE as Google's markdown export gives it
after a sync, is upgraded to 0.2.0's way once, by its first `sync` or `push` that finds the Doc as the last sync left
it (the upgrade): that run replaces the whole Doc once with FILE as it stands, its comments put back, FILE kept as it
is but for its footer. That is a whole replace, so it is made only where asked: while avoid_whole_replace is true,
the default (config.yaml, below), a `sync`, `push` or `auto FILE --run` not given --replace is refused, exit 3,
nothing written, but with the Docs API off, synced 0.1.0's way as below, or with conflict markers left in FILE,
refused as such. Where the Doc changed, a `sync` first merges it by md2gdoc 0.1.0's way of syncing and writes
FILE again as Google's markdown export gives it, and the run prints the diff of that write; the upgrade follows once
both sides are in sync (a `push` is refused then, exit 3). With the Docs API off the file is not upgraded, and every
`sync` that finds FILE changed writes it again 0.1.0's way, the diff printed. A run that does not upgrade it says
why. Below, "0.1.0's way" marks what holds for such a file alone, "0.2.0's way" what holds for the other.

commands:
  init FILE      create the Doc from FILE as written and write the state file; prints the Doc's link
  init FILE MORE...  one Doc for several files, a file group: FILE's text first, then each of MORE under a
                 paragraph `md2gdoc file: PATH`, its file mark, PATH from FILE's folder; the options go after
                 the files. Every later command names FILE alone and reads and writes the whole group; FILE
                 holds the one state file. A file mark deleted, renamed, doubled or put in another order in
                 the Doc refuses pull and sync until it is put back; a mark moved up or down hands the lines
                 it passed to the file on its other side, and text above the first mark is FILE's. A file that
                 holds a line starting with `md2gdoc file: `, indented or not, or opens a fenced block or
                 an HTML comment it never closes, cannot be in a group. To add or remove a file later, edit
                 `files` in the state file; the next push or sync carries it to the Doc
  init FILE --doc ID  attach FILE, new or empty, to the Doc with id ID (the /d/ID/ part of its link): write
                 its text to FILE and the state file; a Doc the script did not make needs a `--scope drive`
                 profile; refused with --name or --folder, or when FILE holds text; with MORE, the
                 Doc must hold their file marks, and each file, new or empty, gets its part
  pull FILE      carry the Doc's changes onto FILE, which keeps its own shape and its HTML comments away from
                 the changed lines; refused when FILE changed since the last sync; --force carries them all
                 the same and takes the Doc's side where FILE changed too or a change cannot be carried
                 (md2gdoc 0.1.0's way of syncing: undoes the converter's noise first, and --force writes the
                 Doc's text as it is, changed or not); a change the Doc made that cannot be carried is written
                 to FILE as a
                 conflict, as sync does; refused while the Doc holds a pending suggestion, which
                 the export cannot tell from the text (push, sync and init --doc refuse it too; a dry run of
                 init makes no call)
  push FILE      write FILE's changes to the Doc; refused when the Doc changed since the last sync, or while
                 it holds a pending suggestion, which a whole replace would drop. Changed
                 lines are edited in place through the Docs API, so comments and formatting elsewhere stay:
                 inside a paragraph, a heading, a list, a table's cells and a code block's lines, a box ticked
                 in FILE shown in the Doc as an open box with the text `[x]` (`tick` in config.yaml); a change
                 no measured request writes in place, as a new or moved code block, rule or quote, a footnote,
                 an image, a table's row deleted, is written by rewriting the smallest block that holds it (the
                 list, the table, the code block, the paragraphs it changed) where its requests are proven, its
                 comments put back, else refused, exit 3, nothing written, the block and the reason said, and
                 `--replace` named as the way out (the whole replace is made only by a run given --replace, or
                 where `avoid_whole_replace: false` in config.yaml or the state file, which makes it in place of
                 that refusal and says so; an edits-only file still refuses); the
                 footer added or taken away is a block of its own, and where it cannot be written the Doc's
                 footer is left as it is, said so, and the rest written; after a write the Doc
                 is read again and must read as FILE, else exit 3. 0.1.0's way: a diff that ticks a box, changes a
                 `-` list's nesting, or changes, adds or removes a table, code, a quote, an image or a rule
                 replaces the whole Doc. A whole replace writes the comments
                 again at their text, by you, naming each author; a closed fence at the margin is sent as
                 code lines alone, so its language and its spelling (backticks or tildes, how many) are never
                 a reason to write the Doc: changed alone, nothing is pushed, and FILE keeps them
  sync FILE      merge both sides' changes since the last sync, write FILE, push the Doc; a line changed
                 differently on both sides is written to FILE between <<<<<<< api-edited (FILE's version) and
                 >>>>>>> hand-edited (the Doc's), nothing is pushed, and the exit code is 2; remove the
                 markers, keeping the lines you want, and the next sync sends what FILE holds there to
                 the Doc; marker lines FILE held before that sync, or at the last sync, are its own text and
                 are synced as text; a change the Doc made that cannot be carried into FILE is marked so
                 too; refused while the Doc holds a pending suggestion, like pull
  status FILE    which side changed since the last sync
  auto FILE WHEN install or replace FILE's schedule: an unattended run at WHEN, one of `daily 3am`, `every day
                 at 3:30pm`, `daily 15:30`, `weekdays 9am`, `weekends 10am`, `mon,thu 6pm`, `hourly`, `every 2
                 hours`, `every 15 minutes`, or the five fields of a crontab line (`0 3 * * *`). Inside a
                 crontab line a month or a day of the week may be one name (`jan`, `mon`), never a list or a
                 range of names (`mon-fri`), and a step is at most its field's range (`*/70` is refused);
                 `@daily` and any phrase not listed here are refused, never guessed. On macOS the schedule is
                 a launchd agent, ~/Library/LaunchAgents/md2gdoc.auto.NAME.HASH.plist, which runs only while
                 you are logged in (Apple's guide, Creating Launch Daemons and Agents) and, by
                 launchd.plist(5), once at the next wake for times the Mac slept through, which no run here
                 has shown. The next run's time is printed, by this Mac's clock. On the one Mac tried,
                 after its time zone changed (macOS changes it itself when you travel), launchd went on
                 reading schedule times in the old zone, so runs came three hours off the time printed;
                 ending your own copy of the process that times them, `pkill -u $(id -u) -x UserEventAgent`,
                 which macOS starts again, put them right, and logging out and in should do the same and
                 was not tried.
                 Check `md2gdoc auto FILE` after the first time.
                 Refused on macOS: a minute field of `*` or of all sixty minutes, whatever the
                 other fields; a day of the month together with a day of the week, unless one of them is `*`
                 or `*/1`: cron runs `0 0 */2 * 1` only when both days match, launchd when either does; and
                 a line
                 whose listed minutes, hours, days and months combine to more than 600 launchd entries.
                 macOS privacy protections apply to a launchd job and may keep a run from a FILE in a folder
                 macOS protects (launchd.plist(5), CAVEATS); Apple's page on access to files and folders names
                 Desktop, Documents and Downloads; no run has tried one
                 (https://support.apple.com/guide/mac-help/control-access-to-files-and-folders-on-mac-mchld5a35146/mac).
                 On Linux and Windows nothing is installed: exit 1, and what to add by hand is printed, the
                 line for your crontab, or on Windows the `schtasks` command for a daily or weekly time, an
                 hourly step that divides 24 or a minute step that divides 60, and for any other schedule
                 only the program a task you make in Task Scheduler runs; Microsoft's page says `schtasks`
                 asks for a password unless one is given. FILE needs its state file; a file group is
                 scheduled by its lead file. --dry-run prints the plist and writes nothing
  auto FILE      FILE's schedule and its next run, on macOS, and its last unattended run with the result
  auto FILE --off  remove FILE's schedule (macOS); exit 1, the plist kept, when launchd still holds the job 5
                 seconds after unloading it; a job left loaded with its plist gone is unloaded
  auto --list    every md2gdoc schedule on this machine (macOS)
  auto FILE --run  what a schedule runs, the unattended run: as sync, a change it cannot write refused,
                 exit 3, nothing written, or with avoid_whole_replace false the whole Doc replaced, with nobody
                 watching (0.1.0's way: the whole replace when a change needs one, which an
                 edits-only file refuses, exit 3: --edits-only below), but it never opens a browser (a token
                 that is missing or that Google refuses is exit 1; any command run by hand logs in again;
                 Google not reached is one more try after 5 seconds, then exit 1 with the token kept), and
                 on a conflict it writes neither FILE nor the Doc, exit 2, until `sync FILE` by hand writes
                 both versions to FILE. After a conflict or a refused token every later run does the same and
                 nothing notifies you: `auto FILE` shows the last run. Each run appends one line to auto.log
                 in the profile's folder, a JSON
                 object of time, file, exit, reason and message
  --no-footer    on init, pull, push, sync: no footer; by default every synced file and its Doc end with the
                 heading `## Read-only Footer - DO NOT EDIT BELOW` (a Heading 2 in the Doc; a level 1 to 5 set on
                 either side kept there; the paragraph `Read-only Footer For Sync` of earlier versions still read,
                 and made the heading at that side's next write for an edit, except under a code block in the
                 Doc; a footer the Doc gets again, after a person deleted it or --no-footer was lifted, goes in
                 under the old label first)
                 and a list of `md2gdoc sync last change: 2026-10-30 09:43am PDT` (this machine's clock and
                 zone), FILE's path from the repository root in backticks, and the Doc's link, refreshed by
                 whichever command writes that side and never read as a change (each file of a file group
                 has its own, refreshed when that file is written); remembered in the state file, so one
                 --no-footer is enough. The label and three `*`, `-` or `+` items are read as the footer in two
                 cases only: the link is this Doc's own, wherever they stand; or they are a label and a
                 list at the margin, outside code, with nothing under them but list items put right under
                 the list, as a tool appends a task line. Lines under the footer are FILE's text, and the next
                 write puts the footer back at the end. Any other text of that shape is FILE's own: a copy
                 with another Doc's link above other text, one in a fenced block, the old label's words as a
                 heading, three bare lines
  --edits-only   on push, sync: from now on write this file's Doc by edits alone, so every heading keeps its link
                 (#heading=...) and the Doc its outline, which a whole replace renews; the upgrade of a
                 file last synced by md2gdoc 0.1.0 then waits for a run given --replace; synced 0.1.0's way, a
                 push whose changes need the whole replace is refused, exit 3, the Doc untouched (sync has
                 written FILE by then; the next sync tries again), and a dry run says so too; synced by
                 md2gdoc 0.2.0's way of syncing, every write is edits or a block's rewrite already, a whole
                 replace made by --replace, and
                 where avoid_whole_replace is false the replace it would make in place of a refusal is refused
                 instead, said;
                 remembered in the state file as `edits_only` once the run ends without a refusal (a dry run
                 remembers nothing). --replace allows the whole replace for one run
  --version      alone, no command: md2gdoc's version, and run from its git checkout, the commit and date
  --dry-run      on any command: say what would happen, change nothing (status: local side only, no network;
                 push and sync: with --json, `write` says edits, block (a block's rewrite among them) or
                 replace; a change the run would refuse is exit 3 there too, reason refused_block, or with
                 avoid_whole_replace false, write replace and refusal)
  --json         on any command: one JSON object on stdout and nothing else: command, file, exit, reason (a
                 fixed word: created, attached, pulled, pushed, synced, status, in_sync, nothing_to_push,
                 conflict, markers, refused_doc_changed, refused_file_changed, refused_suggestions,
                 refused_marks, refused_control_chars, refused_replace, error; upgraded, refused_upgrade (not asked
                 for, below); 0.2.0's way: conflict_unmarkable,
                 refused_doc_emptied, refused_requests, check_failed, refused_block (a change written neither
                 in place nor by its block's rewrite, with block, why and cause; with avoid_whole_replace
                 false the whole replace instead, its refusal an object of those); an upgrade cut short:
                 upgrade_unfinished, refused_upgrade_unfinished, refused_upgrade_changed; from auto:
                 scheduled, schedule, no_schedule,
                 unscheduled, schedules, by_hand), message (the prose), files (a file group's, FILE
                 first), and per
                 command written, pushed, conflicts, version, link, the diffs,
                 suggestions and warnings, write (edits or replace, with requests, or why and the comments
                 put back); for agents (docs/agents.md)
  --account NAME on any command: the profile to use (default: $MD2GDOC_ACCOUNT, else `default`)
  --scope NAME   on any command but auto: `drive.file` (default) or `drive`; chosen at a profile's first login,
                 then remembered in its token

reading the Doc:
  Every command that reads the Doc takes a settled read: the markdown export, `documents.get`, and the export
  again, {READ_GAP:g} seconds after the first. The two exports must agree byte for byte and show the code
  `documents.get` holds: at least one backtick when it holds a run in the code font outside a code block, a fenced
  block for each code block. Else all three are read again, {READ_TRIES} times at most. When none settles and every
  export read agrees with every other, they are taken as the Doc's text with a warning; otherwise exit 1. Nothing is
  written then, unless the read is the one after a write to the Doc: the Doc is written, the state file is not, and the
  next sync reads both sides as changed and merges them. A push by edits carries the revision of that
  `documents.get`, so Google refuses it when the Doc changed since; before a whole replace one more export is read
  and must be the settled one, else exit 3. So a command that reaches Google waits {READ_GAP:g} seconds or more,
  and one that writes the Doc, `push`, `sync` or `init`, {2 * READ_GAP:g} or more.

setup (once per profile; the full walkthrough is docs/setup.md at github.com/chadn/md2gdoc):
  1. a Google Cloud project with the Drive API and the Google Docs API enabled and an OAuth consent screen, scope
     https://www.googleapis.com/auth/drive.file only (.../auth/drive for a `--scope drive` profile),
     published (In production)
  2. an OAuth client of type Desktop app, its JSON saved as {CLIENT_FILE} in the profile's folder (below)
  3. the first command that needs Google opens a browser once; the token is cached and refreshes itself
  The script sees only the Docs it created (drive.file): let `init` make each Doc. To sync a Doc made by
  hand, a second profile with `--scope drive`, best under a Google account that holds little else.
  Run: `uv run --script md2gdoc.py ...`; or `uv tool install git+https://github.com/chadn/md2gdoc` once and
  `md2gdoc ...`; or `pip install google-api-python-client google-auth-oauthlib google-auth-httplib2` once and
  `python md2gdoc.py ...`.

files:
  FILE{STATE_SUFFIX}       the state file next to FILE: Doc id, link, Drive version, the snapshot of
                       what the Doc held after the last sync and of what FILE held (the merge base), and
                       `footer: false` after --no-footer, `edits_only: true` after --edits-only; for a file
                       group, `files`, the other files'
                       paths from FILE's folder; commit it, so a clone syncs the same Doc; `rules` 1 (md2gdoc
                       0.1.0's way of syncing): the normalizing rules (how md2gdoc evened out the noise in Google's
                       export) that wrote the two texts, normalized again by the next command
                       where an older md2gdoc wrote a lower number, status and a refused one too, dry runs aside,
                       which says so when a line came out different; `rules` 2 (md2gdoc 0.2.0's way of syncing),
                       what init and the
                       upgrade write: both texts as read, nothing normalized; a higher number than this md2gdoc
                       knows is refused, exit 1; `taking_over` marks an upgrade in progress: written when the
                       upgrade begins to write the Doc and gone when it ends, it holds what the next sync needs to
                       finish it, never by a pull (exit codes, 3, says what stops it)
  <config>/NAME/       one folder per profile, NAME the account name, holding that profile's {CLIENT_FILE}
                       (the OAuth client, from a Cloud project under that Google account) and {TOKEN_FILE} (the
                       cached token, which remembers the scope); neither is ever in a repository; and
                       once FILE has a schedule, auto.log, one line per unattended run, and auto.out, what
                       launchd caught of a run's own output
  <config>/config.yaml  the settings of every synced file, written whole at the start of the first init, pull, push
                       or sync without --dry-run, before the command runs, so also by one that then fails (status,
                       auto and any dry run only read it): each option with its default and its other
                       values commented out under it: account, scope, footer, edits_only, avoid_whole_replace
                       (true by default; false: where a file synced 0.2.0's way would refuse a change edits cannot
                       write, refused_block, the whole Doc is replaced instead, as --replace does, and said; and a
                       file synced 0.1.0's way is upgraded unasked, which true refuses, refused_upgrade), read_gap
                       (the seconds between the two exports of a read, 2 to 60), and tick, which a file synced
                       0.1.0's way does not read. A flag of the run comes first, then $MD2GDOC_ACCOUNT, then the
                       state file's own key, then this file, then the default, each option at the places it has;
                       a line of another shape, an unknown option or a value it does not take is a warning, and
                       the default stands, and so is a state file's key of a value its option does not take;
                       new_block, footnote and image are not built yet, a warning too. Read by md2gdoc itself:
                       `key: value` lines and `#` comments only
  <config>             $MD2GDOC_CONFIG_DIR; else on Windows %APPDATA%\\md2gdoc; else $XDG_CONFIG_HOME/md2gdoc,
                       else ~/.config/md2gdoc

exit codes:
  0  done            1  usage, setup, state file or Google error; auto FILE WHEN on Linux and Windows, where
     nothing is installed, and auto --off and --list there; an install or a removal launchd refused; a read
     of the Doc that did not settle (reading the Doc, above)
  2  conflict: both sides changed one line (sync, and pull by md2gdoc 0.2.0's way of syncing; auto --run, which
     then writes neither
     FILE nor the Doc), or
     FILE, or a file
     of its group, still holds conflict markers (sync, push): more marker lines than it held before the sync
     that marked the conflict
  3  refused: push when the Doc changed since the last sync, pull when FILE did (sync, or pull --force);
     sync when the Doc changed between its export and its push (run it again); pull, push, sync and
     init --doc while the Doc holds a pending suggestion (accept or reject it in the Doc); pull, sync and
     init --doc when a file group's file marks in the Doc are not the ones expected; md2gdoc 0.1.0's way of
     syncing: push and sync of an edits-only file when the changes need a whole replace; 0.2.0's way: push, sync
     and auto --run when a
     change can be written neither in place nor by rewriting its block, nothing written, the block and the
     reason said (`sync --replace` writes FILE to the Doc whole instead); pull and sync when the Doc was emptied
     of words since the last sync (`pull --force` writes the empty Doc into FILE, `sync --replace` FILE into the
     Doc), push and sync when Google refused the requests, and push and sync when the Doc does not read as FILE
     after the write (the state file as it was, so the next sync merges what the Doc then holds); pull, pull
     --force and --edits-only while an upgrade cut short is not finished; sync, push and auto --run of a file
     synced 0.1.0's way while avoid_whole_replace is true and the run is not given --replace, since the upgrade
     replaces the whole Doc (the Docs API off aside), nothing written, reason refused_upgrade
     (`sync --replace` upgrades it); sync, push and auto --run when the
     Doc may have changed since it was cut short, or its record cannot be read: `sync --replace` sends FILE to the Doc,
     overwriting whatever was changed in the Doc since the interrupted run, so copy that out of the Doc first
"""


def state_path(md: Path) -> Path:
    return md.with_name(md.name + STATE_SUFFIX)


def load_state(md: Path) -> dict:
    path = state_path(md)
    if not path.exists():
        if lead := lead_of(md):
            raise SystemExit(f"md2gdoc: {md} is in {lead}'s file group; name {lead}, which reads and writes every "
                             f"file of the group")
        raise SystemExit(f"md2gdoc: no state file {path}; run `init {md}` first")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise SystemExit(f"md2gdoc: state file {path} is not JSON ({e}); restore it from git") from None
    wrong = [key for key, kind in STATE_KEYS.items()
             if not isinstance(state, dict) or type(state.get(key, 0 if key == "rules" else None)) is not kind]
    if not wrong and state.get("rules", 0) < 0:
        wrong = ["rules"]
    if wrong:
        raise SystemExit(f"md2gdoc: state file {path} is not one md2gdoc wrote (no {', '.join(wrong)} of the kind "
                         f"it writes); restore it from git")
    wrote = state.get("rules", 0)
    if wrote == RULES_B:
        return state  # its two texts as read (PD-005, R2): nothing to normalize again
    if wrote > RULES_B:
        raise SystemExit(f"md2gdoc: state file {path} was written by a newer md2gdoc (rules {wrote}; this one has "
                         f"{RULES_B}), whose text this one would read as changed; update md2gdoc")
    if wrote < RULES:
        # A stored line the file holds today, as today's rules read it, is today's already and stays: the normalizer
        # run twice drops a second backslash (`\\*`), which would make a change of a line nobody touched.
        try:
            keep = set(normalize(read_group(md, state, missing_ok=True)).split("\n"))
        except SystemExit:
            keep = set()  # a file group the command is about to refuse
        local = _refreshed(state["local"], None, keep)
        snapshot = _refreshed(state["snapshot"], local, keep)
        state[REFRESHED] = {"from": wrote, "to": RULES, "lines": max(_lines_apart(state["local"], local),
                                                                     _lines_apart(state["snapshot"], snapshot))}
        state.update(local=local, snapshot=snapshot, rules=RULES)
    return state


def _refreshed(stored: str, src: str | None, keep: set[str]) -> str:
    """A state file's text normalized again, but for the lines of `keep`."""
    new = normalize(stored, src)
    a, b = stored.split("\n"), new.split("\n")
    if len(a) != len(b):
        return new
    return "\n".join(old if old in keep else line for old, line in zip(a, b))


# What every state file holds, and of which kind; `rules` may be missing, in one from before PT-057.
STATE_KEYS = {"doc_id": str, "link": str, "version": int, "snapshot": str, "local": str, "rules": int}
REFRESHED = "refreshed"  # in a state just loaded and normalized again, until `_out` reports it; never in the file
# In a state file from a sync that wrote conflict markers until a sync completes or a pull or push writes the state
# (PD-004): `local` and `snapshot`, the Doc's text of that sync in the two forms, which is the base of the next sync
# once the file is read, and `steps`, one pair of texts for `put_back` per sync that marked a conflict since.
PENDING = "pending"


def _base_id(state: dict) -> str:
    """A short name for the base a `pending` was written beside, so one left by a script that does not know the key,
    which moves the base and keeps the key, counts for nothing."""
    return hashlib.sha256((state["local"] + "\0" + state["snapshot"]).encode("utf-8")).hexdigest()[:16]


def pending(state: dict) -> dict | None:
    """The state's `pending` where it is of the kind `cmd_sync` writes, beside the base it was written beside; one of
    another kind, or of another base, counts for nothing."""
    waits = state.get(PENDING)
    if (isinstance(waits, dict) and isinstance(waits.get("local"), str) and isinstance(waits.get("snapshot"), str)
            and waits.get("base") == _base_id(state)
            and isinstance(waits.get("steps"), list)
            and all(isinstance(step, list) and len(step) == 2 and all(isinstance(text, str) for text in step)
                    for step in waits["steps"])):
        return waits
    return None


def _divider_left(local: str, waits: dict) -> bool:
    """Whether the file holds more `=======` lines than any text of the conflict held: the middle line of a marker
    block whose two outer lines were removed. A `=======` under a title is a heading and was there before."""
    count = lambda text: text.split("\n").count("=======")
    return count(local) > max(count(text) for text in [waits["local"], *(t for step in waits["steps"] for t in step)])


def _lines_apart(a: str, b: str) -> int:
    ops = difflib.SequenceMatcher(None, a.split("\n"), b.split("\n"), autojunk=False).get_opcodes()
    return sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in ops if tag != "equal")


def save_state(md: Path, state: dict) -> None:
    # newline="\n" on every platform, so a Windows checkout does not rewrite a committed file with CRLF
    state = {**{key: value for key, value in state.items() if key != REFRESHED},
             "rules": RULES_B if state.get("rules") == RULES_B else RULES}
    state_path(md).write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def read_md(md: Path) -> str:
    r"""The file's text with `\n` line endings, whatever the file uses; `write_md` gives each line its own back."""
    if not md.is_file():
        raise SystemExit(f"md2gdoc: {md} is not a file")
    return md.read_text(encoding="utf-8")  # universal newlines: CRLF and a lone CR read as \n


def write_md(md: Path, text: str) -> None:
    """Write the file, changing only the lines whose text changed: every other line keeps its own bytes, its line end
    included (`own_lines`). A byte order mark and the last line's end are `text`'s."""
    old = md.read_bytes().decode("utf-8") if md.is_file() else ""
    md.write_bytes(own_lines(old, text).encode("utf-8"))


def own_lines(old: str, text: str) -> str:
    """A text whose lines end in `\\n`, with the line ends of the file it is written to: a line the file holds, or one
    changed in its place, keeps that line's, CRLF, LF or a lone CR; a new line takes the one most of the file's lines
    have, LF in an empty file, on every platform. `restore` does this for the carry, whose texts `read_md` gives with
    `\\n` alone; it is the simulation's (tests/test_release_b.py `OneCarry`), and gives a changed line the usual end
    and a new last line the old one's."""
    mark = "\ufeff" if text.startswith("\ufeff") else ""
    had = re.findall(r"([^\r\n]*)(\r\n|\r|\n|\Z)", old.removeprefix("\ufeff"))
    had = [x for x in had if x != ("", "")]
    was = [line for line, _ in had]
    ends = collections.Counter(end for _, end in had if end)
    usual = ends.most_common(1)[0][0] if ends else "\n"
    if len(ends) < 2:  # one kind throughout: no line to find
        return text.replace("\n", usual)
    lines = text.removeprefix("\ufeff").split("\n")
    out = [usual] * (len(lines) - 1) + [""]  # what follows the last `\\n`, nothing where the text ends in one
    i = j = 0
    for a, b in [*_kept(was, lines[:-1]), (len(was), len(lines) - 1)]:  # each kept line, and before it the changed
        if a - i == b - j:  # as many in place of as many: each the one changed
            for n in range(a - i):
                out[j + n] = had[i + n][1] or usual
        if b < len(lines) - 1:
            out[b] = had[a][1] or usual  # none: the file's last line, with no end, which is not the last now
        i, j = a + 1, b + 1
    for n in range(1, len(lines)):  # an empty line's LF right after a lone CR would read as one line end, CRLF
        if not lines[n] and out[n] == "\n" and out[n - 1] == "\r":
            out[n] = "\r"
    return mark + "".join(line + end for line, end in zip(lines, out))


MOST_CHANGED, MOST_STEPS = 1000, 2_000_000


def _kept(a: list[str], b: list[str]) -> list[tuple[int, int]]:
    """The lines of `a` that stand in `b`, as pairs in order, the most there can be: Myers' shortest edit script, so a
    line no edit touched is never taken for a changed one, however often its text stands in the file. (Where equal
    lines stand side by side and one is deleted or added, no text tells which.)

    Its time grows with the square of the lines changed, so it is bounded: past MOST_CHANGED lines deleted and added,
    the texts are cut at each line that stands once on both sides, the longest run of those in one order, and each
    part between two cuts is read alone by the same bound. A part that itself changes more, or more than 100 lines once
    MOST_STEPS steps are taken, is read 100 changes at a time, each time on from the furthest point reached. So an
    untouched line can be missed, and get the usual line end, only in a write that deletes and adds more than
    MOST_CHANGED lines: in such a part, or where more single lines were moved past it than stood still."""
    out: list[tuple[int, int]] = []
    steps = [MOST_STEPS]

    def read(i: int, i2: int, j: int, j2: int, cut: bool) -> None:
        most = MOST_CHANGED if steps[0] > 0 else 100
        pairs, x, y = _shortest(a, b, i, i2, j, j2, most, steps)
        if cut and (x, y) != (i2, j2):
            once = [collections.Counter(a[i:i2]), collections.Counter(b[j:j2])]
            at = {line: n for n, line in enumerate(b[j:j2], j) if once[0][line] == once[1][line] == 1}
            marks = _longest_run([(n, at[line]) for n, line in enumerate(a[i:i2], i) if line in at])
            for n, m in [*marks, (i2, j2)]:
                read(i, n, j, m, False)
                if (n, m) != (i2, j2):
                    out.append((n, m))
                i, j = n + 1, m + 1
            return
        out.extend(pairs)
        while (x, y) != (i2, j2):
            pairs, x, y = _shortest(a, b, x, i2, y, j2, 100, steps)
            out.extend(pairs)

    read(0, len(a), 0, len(b), True)
    return out


def _longest_run(pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Of pairs in order of their first number, the longest run whose second numbers rise too."""
    ends: list[int] = []  # the last second number of the best run of each length, and where in `pairs` it stands
    last: list[int] = []
    before: list[int] = []
    for n, (_, y) in enumerate(pairs):
        k = bisect.bisect_left(ends, y)
        before.append(last[k - 1] if k else -1)
        ends[k:k + 1], last[k:k + 1] = [y], [n]
    out, n = [], last[-1] if last else -1
    while n >= 0:
        out.append(pairs[n])
        n = before[n]
    return out[::-1]


def _shortest(a: list, b: list, i: int, i2: int, j: int, j2: int, most: int, steps: list
              ) -> tuple[list[tuple[int, int]], int, int]:
    """The equal lines of `a[i:i2]` and `b[j:j2]` on the shortest edit script between them, and the point it reached:
    the end of both, or after `most` lines deleted and added the furthest point (E. W. Myers, "An O(ND) Difference
    Algorithm and Its Variations", 1986, the greedy algorithm). `steps` counts down what it tried."""
    rows: list[list[int]] = []  # rows[d][n]: how far in `a` the diagonal 2n - d is reached with d changes
    end, d = None, 0
    while end is None:
        row = []
        was = rows[-1] if rows else [0]
        for n in range(d + 1):
            k = 2 * n - d
            x = 0 if not d else was[0] if not n else was[n - 1] + 1 if n == d else max(was[n], was[n - 1] + 1)
            while i + x < i2 and j + x - k < j2 and a[i + x] == b[j + x - k]:
                x += 1
            row.append(x)
            if i + x >= i2 and j + x - k >= j2:
                end = n
                break
        rows.append(row)
        steps[0] -= d + 1
        if end is None and d == most:
            end = max((n for n, x in enumerate(row) if i + x <= i2 and j + x - 2 * n + d <= j2),
                      key=lambda n: 2 * row[n] - 2 * n)
        d += 1
    d, n = len(rows) - 1, end
    x = rows[d][n]
    point, out = (i + x, j + x - 2 * n + d), []
    while True:
        k = 2 * n - d
        came = 0 if not d else rows[d - 1][0] if not n else rows[d - 1][n - 1] + 1 if n == d else \
            max(rows[d - 1][n], rows[d - 1][n - 1] + 1)
        while x > came:
            x -= 1
            out.append((i + x, j + x - k))
        if not d:
            return out[::-1], *point
        if n == d or n and rows[d - 1][n - 1] + 1 == came:
            n, x = n - 1, came - 1
        d -= 1


def diff(a: str, b: str, a_name: str, b_name: str) -> str:
    return "".join(difflib.unified_diff(a.splitlines(True), b.splitlines(True), a_name, b_name))


# The file group (PT-044, PD-003): the markdown files one Doc holds. The first, the lead file, has the state file,
# whose `files` lists the others by their path from the lead file's folder. A command reads the group as one joined
# text, the lead file's body and then each other file's under its file mark, a paragraph of its own, and writes it
# back split at the marks, so the snapshot, the merge and the push work on the joined text as on one file. A state
# file without `files` is a group of one, read and written as before.

FILE_MARK = "md2gdoc file: "


class Marks(Exception):
    """The file marks of a text are not the ones expected; the one argument says how."""


def group_paths(md: Path, state: dict) -> list[Path]:
    return [md, *(md.parent / name for name in state.get("files", []))]


def who(md: Path, state: dict) -> str:
    """The file side in a message: the file, or the group when a change may be in any of its files."""
    return f"{md}'s file group" if state.get("files") else str(md)


def group_names(md: Path, more: list[str], attach: bool = False) -> list[str]:
    """`init FILE MORE...`: each other file's path from the lead file's folder, as the state file lists it."""
    names: list[str] = []
    for path in (md, *(Path(arg) for arg in more)):
        if lead := lead_of(path):
            raise SystemExit(f"md2gdoc: {path} is already in {lead}'s file group")
    for arg in more:
        path = Path(arg)
        try:  # the path as given, a link not followed, so the mark names the file the user named
            name = Path(os.path.relpath(os.path.abspath(path), os.path.abspath(md.parent))).as_posix()
        except ValueError:  # Windows: another drive has no path from the lead file's folder
            raise SystemExit(f"md2gdoc: {path} is on another drive than {md}; a file group shares one") from None
        if why := _bad_name(md, name, names):
            raise SystemExit(f"md2gdoc: {path} {why}")
        if not attach and not path.is_file():
            raise SystemExit(f"md2gdoc: {path} is not a file")
        names.append(name)
    return names


def _bad_name(md: Path, name: str, before: list[str]) -> str | None:
    """Why a path cannot be the next of a group's `files`, or None; asked of each file `init` names and of each
    entry of a state file, which a person may have edited."""
    if not isinstance(name, str) or not name.strip():
        return "is not a path"
    if os.path.abspath(md.parent / name) == os.path.abspath(md) or name in before:
        return "is named twice"
    if "`" in name:
        return "has a backtick in its path, which a file mark cannot hold"
    if state_path(md.parent / name).exists():
        return f"has a state file, {state_path(md.parent / name)}, so a Doc of its own"
    return None


def lead_of(path: Path) -> Path | None:
    """The lead file of the file group that lists `path`, from the state files in the path's folder and, inside a
    repository, in each folder above it through the repository root; None when no state file there lists it."""
    full = Path(os.path.abspath(path))
    above = [full.parent, *full.parent.parents]
    root = next((i for i, folder in enumerate(above) if (folder / ".git").exists()), 0)
    for folder in above[:root + 1]:
        for state_file in sorted(folder.glob("*" + STATE_SUFFIX)):
            try:
                names = json.loads(state_file.read_text(encoding="utf-8")).get("files") or []
                if any(os.path.abspath(folder / name) == str(full) for name in names):
                    return state_file.with_name(state_file.name[:-len(STATE_SUFFIX)])
            except (OSError, ValueError, AttributeError, TypeError):  # not a state file of this tool: not a group
                continue
    return None


def marks(text: str) -> list[tuple[int, str]]:
    """(line index, path) of each file mark in a text; the path with or without its span, which a Doc may lose."""
    return [(i, line[len(FILE_MARK):].strip().strip("`")) for i, line in enumerate(text.split("\n"))
            if line.startswith(FILE_MARK)]


def _unjoinable(text: str) -> str | None:
    """Why a file cannot be one of several in a joined text, or None: what would pass for a file mark, or swallow
    the next file's. The join check; what Google's import does to each case is measured in chadkit/work/PT-045/."""
    # a fence opener up to three spaces in is a fence to the import, which runs it to the end of the Doc when
    # nothing closes it (endings.out.md); four spaces in, under a list item, the import closes it (uncaught.out.md)
    lines = [re.sub(r"^ {1,3}(?=```|~~~)", "", line) for line in text.split("\n")]
    i = 0
    while i < len(lines):
        fence = _FENCE.match(lines[i])
        if fence:
            close = _find_close(lines, i + 1, fence.group(1))
            if close is None:
                return "opens a fenced block it never closes"
            i = close + 1
            continue
        if _COMMENT_OPEN.match(lines[i]) and not any("-->" in line for line in lines[i:]):
            return "opens an HTML comment it never closes"
        i += 1
    # As written, fenced or not; once an escape is dropped (`md2gdoc file\: x`); indented, since the import drops a
    # paragraph's indent and the line comes back at the margin (uncaught.out.md); or with a character written as an
    # entity, which the import decodes (`md2gdoc file&#58; x`, endings.out.md).
    forms = (text, normalize(text), html.unescape(text))
    if any(marks(line.lstrip(" \t")) for form in forms for line in form.split("\n")):
        return f"holds a line that starts with `{FILE_MARK}`, the file mark"
    return None


def read_group(md: Path, state: dict, missing_ok: bool = False) -> str:
    """The text a command reads as the file: the file's own, or for a group the joined text, each file's body
    without its footer, a file mark before every file but the lead file, and one footer when every file has one."""
    names = state.get("files") or []
    for n, name in enumerate(names):
        if why := _bad_name(md, name, names[:n]):
            raise SystemExit(f"md2gdoc: `files` in {state_path(md)} names {name!r}, which {why}")
    paths = group_paths(md, state)
    texts = ["" if missing_ok and not path.is_file() else read_md(path) for path in paths]
    if len(paths) == 1:
        return texts[0]
    pieces: list[str] = []
    footers: list[list[str] | None] = []
    for n, (path, text) in enumerate(zip(paths, texts)):
        if why := _unjoinable(text):
            raise SystemExit(f"md2gdoc: {path} {why}; a file group cannot hold it")
        body, footer = split_footer(text, state.get("doc_id"))
        footers.append(footer)
        if n:
            pieces.append(f"{FILE_MARK}`{state['files'][n - 1]}`")
        if body.strip("\n"):
            pieces.append(body.rstrip("\n") if n == 0 else body.strip("\n"))
    return with_footer("\n\n".join(pieces) + "\n", footers[0] if all(footers) else None)


# PD-005, R9: an md that holds one of these is refused before any call to Google, U+0000 and every character below
# U+0020 but tab, LF and CR, since Google's import drops them or makes U+000B a line break (TX-008, CB-309 to CB-311,
# LE-589 raw), so the gdoc would not read as the md. md2gdoc writes none itself (`controls_taken`), so only one a
# person typed is refused. The refusal prints a command that makes a vertical tab or a form feed a space and removes
# the others from each file it names, in place, every other byte as it was (`clean_command`; tests/test_release_b.py
# `ControlCharacters` runs it).
CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")
CLEAN_PERL = r"perl -pi -e 'tr/\x0b\x0c/  /; tr/\x00-\x08\x0e-\x1f//d'"
CLEAN_PYTHON = ("import sys,pathlib;[(f:=pathlib.Path(a)).write_bytes(f.read_bytes().translate(bytes(32 if c in(11,12) "
                "else c for c in range(256)),bytes([*range(9),*range(14,32)]))) for a in sys.argv[1:]]")
CONTROL_LINES = 5  # the line numbers a message names of each file, the first ones


def clean_command(paths: list[Path]) -> str:
    """The one line that makes a vertical tab or a form feed a space and removes every other control character from
    `paths`: perl's in-place edit, which macOS and most Linux systems have, short enough to read, its paths quoted
    for a POSIX shell, one that starts with `-` given `./` so perl does not take it for an option; on Windows, which
    may have no perl and whose cmd takes no single quotes, the Python that runs md2gdoc, in double quotes."""
    if os.name == "nt":
        def quoted(p) -> str:
            return f'"{p}"' if re.search(r'[\s&()^|<>"]', str(p)) else str(p)
        return " ".join([quoted(sys.executable), "-c", f'"{CLEAN_PYTHON}"', *(quoted(p) for p in paths)])
    return " ".join([CLEAN_PERL, *(shlex.quote(("./" if str(p).startswith("-") else "") + str(p)) for p in paths)])


def control_found(paths: list[Path]) -> list[dict]:
    """Each file of `paths` that holds a control character (CONTROL): the character first found, the first
    CONTROL_LINES lines holding one and how many do. A file that is missing is passed over: the command says so
    itself."""
    found = []
    for path in paths:
        if not path.is_file():
            continue
        lines = [(n, m.group()) for n, line in enumerate(read_md(path).split("\n"), 1) if (m := CONTROL.search(line))]
        if lines:
            found.append({"file": str(path), "character": f"U+{ord(lines[0][1]):04X}",
                          "lines": [n for n, _ in lines[:CONTROL_LINES]], "count": len(lines)})
    return found


def control_said(found: list[dict]) -> tuple[str, str]:
    """Where `control_found` found them, as a message says it, and the line that removes them."""
    def at(x: dict) -> str:
        ns = [str(n) for n in x["lines"]]
        more = x["count"] - len(ns)
        if len(ns) == 1:
            return f"line {ns[0]}"
        return f"lines {', '.join(ns)} and {more} more" if more else f"lines {', '.join(ns[:-1])} and {ns[-1]}"
    said = "; ".join(f"{x['file']} holds a control character on {at(x)}, "
                     f"{'the first ' if x['count'] > 1 else ''}{x['character']}" for x in found)
    command = clean_command([Path(x["file"]) for x in found])
    return said, (f"to remove them, a vertical tab or form feed becoming a space and tab, LF and CR kept, changing "
                  f"{'the file' if len(found) == 1 else 'each'} in place, run: {command}")


def control_refused(args, md: Path, state: dict | None = None) -> int | None:
    """PD-005, R9, before `init`, `sync`, `push` or `auto FILE --run` makes any call to Google: a file of the group
    that holds a control character refuses the command, exit 3, nothing written, the state file as it was; else None.
    `init` passes the state it would write; the others pass none, and the state file is read here, a command that
    cannot read it or its `files` left to say so itself. `pull` and `status` send no text of the md: not refused, and
    `status` says the next sync would be."""
    if state is None:
        try:
            state = load_state(md)
        except SystemExit:
            return None
    names = state.get("files") or []
    if not isinstance(names, list) or any(_bad_name(md, name, names[:n]) for n, name in enumerate(names)):
        return None
    found = control_found(group_paths(md, state))
    if not found:
        return None
    verb = "sync" if args.command == "auto" else args.command
    said, clean = control_said(found)
    out = _out(args, md, {key: value for key, value in state.items() if key != REFRESHED})  # nothing saved
    return _finish(args, out, EXIT_MOVED, "refused_control_chars", written=False, pushed=False, control=found,
                   clean=clean_command([Path(x["file"]) for x in found]), errors=[
        f"{verb} refused: {said}; Google's import drops such a character or makes it a line break, so nothing was "
        f"sent and nothing written", clean])


def split_group(text: str, names: list[str]) -> list[str]:
    """The joined text's parts, the lead file's first, each ending with a newline or empty; raises Marks when the
    file marks are not exactly `names`, in order."""
    found = marks(text)
    if [name for _, name in found] != names:
        raise Marks(_marks_differ([name for _, name in found], names))
    lines = text.rstrip("\n").split("\n")
    parts: list[str] = []
    start = 0
    for i in [i for i, _ in found] + [len(lines)]:
        part = lines[start:i]
        while part and part[-1] == "":
            part.pop()
        while parts and part and part[0] == "":  # the blank after a mark is the mark's; the lead file keeps its own
            part.pop(0)
        parts.append("\n".join(part) + "\n" if part else "")
        start = i + 1
    return parts


def _marks_differ(found: list[str], names: list[str]) -> str:
    missing = [n for n in names if n not in found]
    extra = [n for n in found if n not in names]
    twice = sorted({n for n in found if found.count(n) > 1})
    said = [f"{word} {', '.join(f'`{n}`' for n in ns)}" for word, ns in (("missing", missing), ("unknown", extra),
                                                                         ("twice", twice)) if ns]
    return "; ".join(said) or "in another order: " + ", ".join(f"`{n}`" for n in found)


def write_group(md: Path, text: str, state: dict) -> bool:
    """Write the text a command made for the file; whether a file was written. A group's text is split at its file
    marks before the first write, so marks that do not match the state file write nothing. A file whose body did not
    change keeps its bytes and its footer's time; a file written takes the footer with its own path."""
    names = state.get("files", [])
    if not names:
        write_md(md, text)
        return True
    body, footer = split_footer(text, state.get("doc_id"))
    try:
        parts = split_group(body, names)
    except Marks as e:
        raise SystemExit(f"md2gdoc: the file marks do not match `files` in {state_path(md)} ({e.args[0]}); nothing "
                         f"written") from None
    wrote = False
    for path, part in zip(group_paths(md, state), parts):
        if path.is_file():
            had, had_footer = split_footer(read_md(path), state.get("doc_id"))
            if normalize(had).strip("\n") == normalize(part).strip("\n") and (had_footer is None) == (footer is None):
                continue
        level = getattr(footer, "level", FOOTER_LEVEL)  # the joined text's label; a file's own heading kept (PT-059)
        if level and path.is_file() and 1 <= getattr(had_footer, "level", 0) <= 5:
            level = had_footer.level
        write_md(path, with_footer(part, footer and Footer([footer[0], f"`{repo_path(path)}`", footer[2]], level)))
        wrote = True
    return wrote


def _marks_at_sync(state: dict) -> list[str]:
    """The file marks the Doc held at the last sync; a file added to or taken from `files` since is not among them
    or still is, which is how the next push carries that change to the Doc."""
    return [name for _, name in marks(state["snapshot"])]


def marks_held(args, out: dict, md: Path, state: dict, doc_body: str, names: list[str], verb: str) -> int | None:
    """Before `pull`, `sync` or `init --doc` writes: the Doc's file marks against `names`, the marks of the last
    sync (the files named, for `init --doc`), since the Doc is where a reader can delete, rename or move one. On a
    difference, the exit code the command returns, after the refusal is printed; else None."""
    found = [name for _, name in marks(doc_body)]
    if not state.get("files") or found == names:
        return None
    if verb == "init":
        return _finish(args, out, EXIT_MOVED, "refused_marks", errors=[
            f"init refused: the Doc's file marks are not the files named ({_marks_differ(found, names)}); each file "
            f"but the first opens in the Doc with a paragraph `{FILE_MARK}PATH`, PATH from {md}'s folder"])
    return _finish(args, out, EXIT_MOVED, "refused_marks", errors=[
        f"{verb} refused: the Doc's file marks changed ({_marks_differ(found, names)}); each file of {who(md, state)} "
        f"but the first opens in the Doc with a paragraph `{FILE_MARK}PATH`; put them back as they were (the Doc's "
        f"version history has them), then run again"])


def split_held(args, out: dict, md: Path, state: dict, text: str, verb: str) -> int | None:
    """Before `pull` or `sync` writes a file: the text to write splits at the marks `files` lists. It does not when
    `files` was edited since the last sync and the change has not reached the Doc (pull), or the Doc changed inside a
    file taken out (sync). The exit code the command returns, after the refusal is printed; else None."""
    names = state.get("files") or []
    if not names:
        return None
    try:
        split_group(text, names)
    except Marks as e:
        way = "push or sync first" if verb == "pull" else "undo that edit, sync, then edit `files` again"
        return _finish(args, out, EXIT_MOVED, "refused_marks", errors=[
            f"{verb} refused: the text to write has other file marks than `files` in {state_path(md)} lists "
            f"({e.args[0]}), as when `files` was edited since the last sync and the Doc changed too; {way}"])
    return None


class Drive:
    """The Drive calls the commands make, and the Docs API calls of the edit path; tests pass a fake with the same
    methods."""

    def __init__(self, creds):
        from googleapiclient.discovery import build  # lazy: the text layer runs without the libraries

        self.api = build("drive", "v3", credentials=creds, cache_discovery=False)
        self.docs = build("docs", "v1", credentials=creds, cache_discovery=False)

    @staticmethod
    def _media(markdown: str):
        import io
        from googleapiclient.http import MediaIoBaseUpload

        return MediaIoBaseUpload(io.BytesIO(markdown.encode("utf-8")), mimetype="text/markdown")

    def create(self, name: str, markdown: str, folder: str | None) -> dict:
        body = {"name": name, "mimeType": "application/vnd.google-apps.document"}
        if folder:
            body["parents"] = [folder]
        f = self.api.files().create(body=body, media_body=self._media(markdown), fields="id,webViewLink,version",
                                    supportsAllDrives=True).execute()
        return {"doc_id": f["id"], "link": f["webViewLink"], "version": int(f["version"])}

    def export(self, doc_id: str) -> str:
        return self.api.files().export(fileId=doc_id, mimeType="text/markdown").execute().decode("utf-8")

    def update(self, doc_id: str, markdown: str) -> int:
        f = self.api.files().update(fileId=doc_id, media_body=self._media(markdown), fields="version",
                                    supportsAllDrives=True).execute()
        return int(f["version"])

    def version(self, doc_id: str) -> int:
        f = self.api.files().get(fileId=doc_id, fields="version", supportsAllDrives=True).execute()
        return int(f["version"])

    def get_doc(self, doc_id: str, comments: bool = False) -> dict:
        """The document JSON; with `comments`, the tabs form that carries the comment threads and their anchors (the
        API wants the three parameters together)."""
        if not comments:  # the view named, since the default for a profile that cannot edit the Doc hides suggestions
            return self.docs.documents().get(documentId=doc_id, suggestionsViewMode="SUGGESTIONS_INLINE").execute()
        return self.docs.documents().get(documentId=doc_id, includeTabsContent=True,
                                         suggestionsViewMode="SUGGESTIONS_INLINE",
                                         commentsViewMode="COMMENTS_VIEW_MODE_INCLUDED").execute()

    def batch_update(self, doc_id: str, requests: list[dict], revision_id: str | None = None) -> dict:
        """One `batchUpdate`; with `revision_id`, refused by Google (400) when the Doc moved since that read."""
        body: dict = {"requests": requests}
        if revision_id:
            body["writeControl"] = {"requiredRevisionId": revision_id}
        return self.docs.documents().batchUpdate(documentId=doc_id, body=body).execute()

    def insert_comment(self, doc_id: str, start: int, end: int, content: str) -> str:
        r = self.batch_update(doc_id, [{"insertComment": {"content": content,
                                                          "range": {"startIndex": start, "endIndex": end}}}])
        return r["replies"][0]["insertComment"]["commentThread"]["commentId"]

    def reply(self, doc_id: str, comment_id: str, content: str) -> None:
        self.batch_update(doc_id, [{"addCommentReply": {"commentId": comment_id, "post": {"content": content}}}])

    def delete_comment(self, doc_id: str, comment_id: str) -> None:
        self.batch_update(doc_id, [{"deleteComment": {"commentId": comment_id}}])

    def lookup(self, doc_id: str) -> dict:
        """The same fields `create` returns, for a Doc that exists (a `drive.file` token gets 404 notFound on one it did
        not make; the export `_attach` runs first gets 403 appNotAuthorizedToFile)."""
        f = self.api.files().get(fileId=doc_id, fields="id,webViewLink,version", supportsAllDrives=True).execute()
        return {"doc_id": f["id"], "link": f["webViewLink"], "version": int(f["version"])}


def config_dir() -> Path:
    """The per-user directory holding the profiles (PD-002): an override, the platform's convention, else XDG."""
    if override := os.environ.get("MD2GDOC_CONFIG_DIR"):
        return Path(override)
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "md2gdoc"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "md2gdoc"


def profile_dir(account: str | None) -> Path:
    """The folder of one profile: `--account`, else $MD2GDOC_ACCOUNT, else `default`."""
    return config_dir() / (account or os.environ.get("MD2GDOC_ACCOUNT") or "default")


def token_scope(token_scopes: list[str] | None, requested: str | None) -> str:
    """The scope a run uses: the token's when it has one, else the request, else `drive.file`.

    A request that differs from the token's scope is an error, since a token is granted for one scope: the
    profile keeps its scope for life, and another scope is another profile.
    """
    held = [u[len(SCOPE_URL):] for u in token_scopes or [] if u.startswith(SCOPE_URL)]
    if held and requested and requested not in held:
        raise SystemExit(f"md2gdoc: this profile logged in with --scope {held[0]}; another scope is another "
                         f"profile (--account), or delete its {TOKEN_FILE} to log in again")
    return held[0] if held else requested or SCOPES[0]


NO_LOGIN = ("an unattended run opens no browser: run a command by hand, such as `md2gdoc status FILE`, to log in "
            "again")
REFRESH_WAIT = 5  # seconds before an unattended run's second and last try at Google's token server


def connect(account: str | None, scope: str | None = None, login: bool = True) -> Drive:
    """The auth path: the profile's cached token, else one browser login with its client file. Without `login`, an
    unattended run (PT-051), nobody is there to answer a browser: a token that is missing or that Google refuses to
    refresh stops the run with a message instead. Google not being reached, as at a wake before the network is up,
    is not a refused token: the run tries once more after REFRESH_WAIT seconds, then stops and says so."""
    from google.auth.exceptions import RefreshError, TransportError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    profile = profile_dir(account)
    token, client = profile / TOKEN_FILE, profile / CLIENT_FILE
    creds = Credentials.from_authorized_user_file(token) if token.exists() else None
    scopes = [SCOPE_URL + token_scope(creds.scopes if creds else None, scope)]
    if creds and creds.expired and creds.refresh_token:
        for last in (False, True):
            try:
                creds.refresh(Request())
                token.write_text(creds.to_json())
            except Exception as e:  # a revoked or expired token (Testing status): log in again
                if login:
                    print(f"md2gdoc: the token did not refresh ({e}); opening the browser", file=sys.stderr)
                elif isinstance(e, RefreshError):  # Google's answer: this token is refused
                    raise SystemExit(f"md2gdoc: the token did not refresh ({e}); {NO_LOGIN}") from None
                elif not isinstance(e, TransportError):  # neither Google's refusal nor the network: not hidden
                    raise
                elif last:
                    raise SystemExit(f"md2gdoc: the network did not reach Google to refresh the token ({e}); the "
                                     f"token is kept, and the next run tries again") from None
                else:
                    time.sleep(REFRESH_WAIT)
                    continue
            break
    if not creds or not creds.valid:
        if not login:
            raise SystemExit(f"md2gdoc: no usable token in {token}; {NO_LOGIN}")
        if not client.exists():
            raise SystemExit(f"md2gdoc: no {client}; save the OAuth client's JSON there (see `--help` under "
                             f"setup)")
        creds = InstalledAppFlow.from_client_secrets_file(client, scopes).run_local_server(port=0)
        token.write_text(creds.to_json())
    return Drive(creds)


def _out(args, md: Path, state: dict | None = None) -> dict:
    """The one object `--json` prints; the prose commands fill the same fields and print lines instead. A file
    group adds `files`, every file of it, the lead file first."""
    out = {"command": args.command, "file": str(md), "dry_run": bool(args.dry_run)}
    if state and state.get("files"):
        out["files"] = [str(path) for path in group_paths(md, state)]
    if state and (was := state.pop(REFRESHED, None)):
        # A state file of older rules, normalized again by `load_state`: kept so at once, since a command that ends in
        # a refusal saves nothing, and said only when a line came out other than it was stored.
        if not args.dry_run:
            try:
                save_state(md, state)
            except OSError:
                pass  # a state file that cannot be written is refreshed again by the next command
        if was["lines"]:
            out["state_refreshed"] = was
            out["warnings"] = [
                f"{state_path(md).name} held both sides as an older md2gdoc normalized them, evening out the noise "
                f"in Google's export its own way (`rules` {was['from']}, now {was['to']}); "
                f"{'would normalize' if args.dry_run else 'normalized'} them again, {was['lines']} "
                f"line{'s' if was['lines'] > 1 else ''} other than stored, so a line that only this changed is "
                f"not read as an edit"]
    return out


def _finish(args, out: dict, code: int, reason: str, *, lines=(), errors=(), **fields) -> int:
    """Print the result and return the exit code: prose lines (stdout, then stderr), or with `--json` one object
    holding `exit`, `reason`, `message` (the prose joined) and every field a command recorded. While `_taking_over`
    holds the result (`args.held`), nothing is printed: it prints the result once, with the take-over's own lines."""
    if getattr(args, "remembered", None) and (code in (EXIT_OK, EXIT_CONFLICT) or reason == "refused_replace"):
        # `remember`: once, a run not refused, or refused by the setting itself (`edits_only`'s own refusal)
        md, keys = args.remembered
        args.remembered = None
        try:  # the state file as the run left it, read as it stands, only these keys set
            kept = json.loads(state_path(md).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            kept = None
        if isinstance(kept, dict) and any(kept.get(k) != v for k, v in keys.items()):
            state_path(md).write_text(json.dumps({**kept, **keys}, indent=2, ensure_ascii=False) + "\n",
                                      encoding="utf-8", newline="\n")
    if (held := getattr(args, "held", None)) is not None:
        held.append((out, code, reason, list(lines), list(errors), fields))
        return code
    warnings = out.get("warnings", [])
    out.update(fields, exit=code, reason=reason, message="\n".join([*warnings, *errors, *lines]))
    if getattr(args, "unattended", False) and not args.dry_run:
        log_run(args, code, reason, out["message"])
    if args.json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        for line in [*warnings, *errors]:  # first, as before: a warning sits above the line it qualifies
            print(line, file=sys.stderr)
        for line in lines:
            print(line)
    return code


def error_object(message: str, argv: list[str]) -> dict:
    """The `--json` object for an error raised as a message, from the arguments as given: the command is the first
    word that is not a flag, the file the second, since the parser may not have accepted them."""
    words = [a for a in argv if not a.startswith("-")]
    return {"command": words[0] if words else None, "file": str(Path(words[1])) if len(words) > 1 else None,
            "dry_run": "--dry-run" in argv, "exit": EXIT_ERROR, "reason": "error", "message": message}


def cmd_init(args, drive) -> int:
    md = Path(args.file)
    if state_path(md).exists():
        raise SystemExit(f"md2gdoc: {state_path(md)} exists; this file already has a Doc")
    names = group_names(md, args.more, attach=bool(args.doc))
    state: dict = {"files": names} if names else {}
    if not args.doc and (code := control_refused(args, md, state)) is not None:  # --doc sends no text of the md
        return code
    out = _out(args, md, state)
    if args.doc:
        return (_attach_b if TAKE_OVER else _attach)(args, out, md, drive, names)
    text = read_group(md, state)
    name = args.name or md.stem
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "created", name=name, lines=[
            f"would create Doc {name!r} from {', '.join(str(path) for path in group_paths(md, state))} "
            f"({len(text.splitlines())} lines) and write {state_path(md)}"])
    d = drive(args.account, args.scope)
    if TAKE_OVER:
        return _init_b(args, out, md, d, state, text, name)
    want = footer_wanted(args, state)
    body, _ = split_footer(normalize(text))
    state.update(d.create(name, push_form(doc_view(body)), args.folder))
    left = (f"the Doc was created, {state['link']}, and no state file written; trash that Doc in Drive and run init "
            f"again")
    footer = rules_1_label(footer_for(want, md=md, link=state["link"], fresh=True))
    if footer is not None:  # the file gets its footer, and the Doc, which the create could not name, gets it by edits
        _, export, doc = read_doc(args, out, d, state["doc_id"], None, left, taken=True)
        raw, _ = split_footer(text)
        write_group(md, with_footer(raw if raw.endswith("\n") else raw + "\n", footer), state)
        doc_full = normalize(export, body)
        # no export guard before a whole replace here: the Doc is seconds old and holds what this command sent
        write_doc(d, state["doc_id"], doc_full, with_footer(doc_full, footer), doc=doc)
    return _record(args, out, md, body, doc_view(body), state, d, "created", left=left)


def _attach(args, out: dict, md: Path, drive, names: list[str]) -> int:
    """`init --doc`: the state file for a Doc that already exists, and its text into FILE, as a first pull; with
    more files, into each at the file marks the Doc holds, which must be theirs."""
    if args.name or args.folder:
        raise SystemExit("md2gdoc: --doc attaches a Doc that exists; --name and --folder are for creating one")
    paths = group_paths(md, {"files": names})
    for path in paths:
        if path.is_file() and read_md(path).strip():
            raise SystemExit(f"md2gdoc: {path} exists and is not empty; init --doc writes the Doc's text into a new "
                             f"or empty FILE")
    out.update(doc_id=args.doc)
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "attached", written=False, lines=[
            f"would write {', '.join(str(path) for path in paths)} from Doc {args.doc} and write {state_path(md)}"])
    d = drive(args.account, args.scope)
    d.export(args.doc)  # first, for its error on a Doc the app may not open (setup.md, PT-022)
    code, export, _ = read_doc(args, out, d, args.doc, "init", taken=True)
    if code is not None:
        return code
    new = normalize(export)
    state = d.lookup(args.doc)
    if names:
        state["files"] = names
    want = footer_wanted(args, state)
    body, doc_footer = split_footer(new, args.doc)
    if (code := marks_held(args, out, md, state, body, names, "init")) is not None:
        return code
    footer = rules_1_label(footer_for(want, doc_footer, md=md, link=state["link"], fresh=doc_footer is None))
    # the Doc, a first pull's source, is not written; its first push adds a footer
    write_group(md, with_footer(body, footer), state)
    state.update(snapshot=body, local=body)
    save_state(md, state)
    return _finish(args, out, EXIT_OK, "attached", written=True, link=state["link"], version=state["version"],
                   lines=[f"attached {md} to {state['link']}"])


def _init_b(args, out: dict, md: Path, d, state: dict, text: str, name: str) -> int:
    """`init` where TAKE_OVER is on (PD-005, R9): the Doc created from the file as written, its footer cut off, so
    that the Doc is Google's import of the file, the one the carry is proven on; the footer, which names the Doc's
    link and so cannot be sent before the Doc exists, then written into the file and into the Doc by sending the file
    again to the Doc only seconds old (no comment, no person on it yet); the state of rules 2, each side as read."""
    want = footer_wanted(args, state)
    body, _ = split_footer(text)
    state.update(d.create(name, body, args.folder))
    doc_id = state["doc_id"]
    left = (f"the Doc was created, {state['link']}, and no state file written; trash that Doc in Drive and run init "
            f"again")
    footer = footer_for(want, md=md, link=state["link"], fresh=True)
    if _api_off(d, doc_id):  # rules 2 write by the Docs API: the state of release 0.1.0's rules, until a run finds it
        return _init_a(args, out, md, d, state, text, want, left)
    sent = text = body
    if footer is not None:
        body = body if body.endswith("\n") else body + "\n"
        text, sent = with_footer(body, footer), to_send(body, footer)
        write_group(md, text, state)
        d.update(doc_id, sent)
    _, export, doc = read_doc(args, out, d, doc_id, None, left)
    imported = export
    if footer is not None and GDOC_LEVEL:  # the label, sent as the old paragraph, made the heading (PT-059)
        export = _label_written(args, out, d, doc_id, export, doc, GDOC_LEVEL, left)
    state.update(version=d.version(doc_id), snapshot=split_footer(export, doc_id)[0],
                 local=_read_back(md, state, True, text), rules=RULES_B)
    save_state(md, state)
    errors = []
    if not _reads_as(imported, sent):
        errors.append(f"the Doc reads otherwise than the file after Google's import; `pull --force` would write it "
                      f"back (docs/features.md lists what the converter loses):\n"
                      f"{diff(sent, imported, f'{md} (sent)', f'{md} (Doc)')}")
    return _finish(args, out, EXIT_OK, "created", pushed=True, doc_id=doc_id, link=state["link"],
                   version=state["version"], lines=[f"created {state['link']}"], errors=errors)


NO_API_RULES = ("the Docs API is not enabled in the Cloud project (docs/setup.md): {} is synced as md2gdoc 0.1.0 "
                "synced it, each push a whole replace of the Doc, until a sync after it is enabled upgrades it to "
                "md2gdoc 0.2.0's way of syncing: one given --replace, or any where avoid_whole_replace is false")


def _api_off(d, doc_id: str) -> bool:
    """Whether the Docs API is off in the profile's Cloud project, as a `documents.get` of the Doc shows; any other
    error is the command's own to meet at its read."""
    try:
        d.get_doc(doc_id)
    except Exception as e:
        return docs_api_off(e)
    return False


def _init_a(args, out: dict, md: Path, d, state: dict, text: str, want: bool, left: str) -> int:
    """`init` where the Docs API is off, after `_init_b` created the Doc from the file as written: the state of rules
    1, as release A's `init` makes it, since rules 2 write the Doc by the Docs API; the Doc written once more, as
    release A sends it, its footer with it. A later run that finds the API on takes it over (`_take_over`), where it
    is given --replace or `avoid_whole_replace` is false, and else is refused (`_unasked`, PT-089)."""
    body, _ = split_footer(normalize(text))
    footer = rules_1_label(footer_for(want, md=md, link=state["link"], fresh=True))
    sent = body
    if footer is not None:
        raw, _ = split_footer(text)
        write_group(md, with_footer(raw if raw.endswith("\n") else raw + "\n", footer), state)
        sent = with_footer(body if body.endswith("\n") else body + "\n", footer)
    d.update(state["doc_id"], push_form(doc_view(sent)))
    out["warnings"] = [*out.get("warnings", []), NO_API_RULES.format(md)]
    return _record(args, out, md, body, doc_view(body), state, d, "created", left=left)


def _attach_b(args, out: dict, md: Path, drive, names: list[str]) -> int:
    """`init --doc` where TAKE_OVER is on (PD-005, R9): as `_attach`, but the file takes the Doc's settled export as
    Google gave it, nothing normalized, and the state is of rules 2; the Doc is not written, so a Doc a person made
    is never replaced at its attach."""
    if args.name or args.folder:
        raise SystemExit("md2gdoc: --doc attaches a Doc that exists; --name and --folder are for creating one")
    paths = group_paths(md, {"files": names})
    for path in paths:
        if path.is_file() and read_md(path).strip():
            raise SystemExit(f"md2gdoc: {path} exists and is not empty; init --doc writes the Doc's text into a new "
                             f"or empty FILE")
    out.update(doc_id=args.doc)
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "attached", written=False, lines=[
            f"would write {', '.join(str(path) for path in paths)} from Doc {args.doc} and write {state_path(md)}"])
    d = drive(args.account, args.scope)
    d.export(args.doc)  # first, for its error on a Doc the app may not open (setup.md, PT-022)
    if _api_off(d, args.doc):  # rules 2 write by the Docs API: release A's attach, a state of rules 1
        out["warnings"] = [*out.get("warnings", []), NO_API_RULES.format(md)]
        return _attach(args, out, md, drive, names)
    code, export, _ = read_doc(args, out, d, args.doc, "init")
    if code is not None:
        return code
    state = d.lookup(args.doc)
    if names:
        state["files"] = names
    want = footer_wanted(args, state)
    body, doc_footer = split_footer(export, args.doc)
    if (code := marks_held(args, out, md, state, body, names, "init")) is not None:
        return code
    footer = footer_for(want, doc_footer, md=md, link=state["link"], fresh=doc_footer is None)
    text = with_footer(controls_taken(body), footer)  # the file without the export's control characters (PT-088)
    write_group(md, text, state)
    state.update(snapshot=body, local=_read_back(md, state, True, text), rules=RULES_B)
    save_state(md, state)
    return _finish(args, out, EXIT_OK, "attached", written=True, link=state["link"], version=state["version"],
                   lines=[f"attached {md} to {state['link']}"])


# The settled read (PD-005, R1). One export is not the Doc: 115 recorded reads were not the export the Doc settled
# on, most often the code without its backticks (CB-001 tool_footer D05, read 3 of 6), and a command that acted on
# one wrote a wrong line to the file, refused its own push or stored the read as the snapshot. So a command reads
# the export, `documents.get`, then the export again READ_GAP seconds after the first, and acts only on two exports
# that agree byte for byte and show the code that `documents.get` holds.

CODE_MARK = ""  # opens and closes a code block in `documents.get`
_BACKTICK = re.compile(r"(?<!\\)`")
_EXPORT_FENCED = re.compile(r"^```+.*?^```+[ \t]*$", re.M | re.S)


def code_held(doc: dict) -> tuple[int, int]:
    """What a `documents.get` holds that its export must show: how many runs in the code font stand outside a code
    block, and how many marks U+E907, two to a code block. A table's cells are read too."""
    mono = marks = 0

    def walk(content: list) -> None:
        nonlocal mono, marks
        inside = False
        for el in content:
            if "paragraph" in el:
                for e in el["paragraph"].get("elements", []):
                    run = e.get("textRun")
                    if not run:
                        continue
                    font = run.get("textStyle", {}).get("weightedFontFamily", {}).get("fontFamily")
                    for part in re.split("(" + CODE_MARK + ")", run.get("content", "")):
                        if part == CODE_MARK:
                            marks += 1
                            inside = not inside
                        elif part.strip() and not inside and font == _MONO["fontFamily"]:
                            mono += 1
            elif "table" in el:
                for row in el["table"].get("tableRows", []):
                    for cell in row.get("tableCells", []):
                        walk(cell.get("content", []))

    walk(doc.get("body", {}).get("content", []))
    return mono, marks


def shows_code(export: str, doc: dict) -> bool:
    """The two counts an export must pass against the `documents.get` read between it and the next: a run in the
    code font outside a code block needs an unescaped backtick outside the export's fences, and the export holds no
    fewer fenced blocks at the margin, each an opening and a closing fence line, than the Doc holds code blocks,
    pairs of marks. Not fence lines against pairs: two code blocks, one exported whole and one as bare lines, give
    two fence lines and lack a block."""
    mono, marks = code_held(doc)
    spans = len(_BACKTICK.findall(_EXPORT_FENCED.sub("", export)))
    return not ((mono and not spans) or len(_EXPORT_FENCED.findall(export)) < marks // 2)


UNCHECKED = "the Doc was not checked for pending suggestions, which its export cannot tell from its text: {}"
NO_DOCS_API = "the Docs API is not enabled in the Cloud project (docs/setup.md)"
NO_RIGHT = "this profile's access to the Doc shows none (Google refused the view that would, as for a viewer)"
UNSETTLED = ("md2gdoc: the Doc's export did not settle: {} reads of it, two around each `documents.get` and "
             "{:g} seconds apart, never gave two that agree and show the code the Doc holds; {}")
TAKEN = ("the Doc's export shows less code than `documents.get` holds, the same in all {} reads of it; taken as the "
         "Doc's text")


def read_doc(args, out: dict, d, doc_id: str, verb: str | None, then: str = "nothing was written; run it again",
             taken: bool = False) -> tuple[int | None, str, dict | None]:
    """The settled read every command takes of the Doc (PD-005, R1): the export, `documents.get`, and the export
    again, READ_GAP seconds after the first: so an edit that lands between them moves an export, and the read is
    taken again. The read is settled when the two exports agree byte for byte and pass `shows_code`
    against that `documents.get`; else all three are read again, READ_TRIES times at most. When no try settles and
    every export read agrees with every other, they are taken as the Doc's with a warning; otherwise the command
    ends, exit 1, with `then` saying what it left. Returns (None, the export, the `documents.get`); with `taken`,
    for release A's paths, the export with its control characters taken out (`controls_taken`), as every text of
    a state of rules 1 is read, the snapshot too.

    With `verb`, the command `pull`, `sync`, `push` or `init`, each `documents.get` is first looked at for pending
    suggestions, since the export cannot tell one from the text and a whole replace would drop them: with any, the
    first value is the exit code the command returns, after the refusal is printed. `out["suggestions"]` is the
    count. Where the Doc cannot be read that way, the Docs API not enabled, or a profile that may only view the
    Doc, to which Google refuses the view that shows suggestions (403, per the SuggestionsViewMode reference; not
    measured), the count is null with a warning, the third value is None, and two exports that agree are the
    settled read, with nothing to count against."""
    exports: list[str] = []
    said = False
    for _ in range(READ_TRIES):
        first, doc = d.export(doc_id), None
        try:
            doc = d.get_doc(doc_id)
        except Exception as e:
            if docs_api_off(e):
                reason = NO_DOCS_API
            elif getattr(getattr(e, "resp", None), "status", None) == 403:
                reason = NO_RIGHT
            else:
                raise
            if verb and not said:
                dropped = "; a whole replace drops any" if verb == "push" else ""
                out["suggestions"] = None
                out["warnings"] = [*out.get("warnings", []), UNCHECKED.format(reason) + dropped]
                said = True
        if verb and doc is not None:
            held = len(pending_suggestions(doc))
            out["suggestions"] = held
            if held:
                return _finish(args, out, EXIT_MOVED, "refused_suggestions", errors=[
                    f"{verb} refused: the Doc holds {held} pending suggestion{'s' if held > 1 else ''}, which its "
                    f"export cannot tell from its text; accept or reject {'them' if held > 1 else 'it'} in the Doc, "
                    f"then run again"]), "", doc
        if READ_GAP > 0:
            time.sleep(READ_GAP)
        second = d.export(doc_id)
        exports += [first, second]
        if first == second and (doc is None or shows_code(first, doc)):
            return None, anchors_dropped(controls_taken(first) if taken else first, doc), doc
    if len(set(exports)) > 1:
        raise SystemExit(UNSETTLED.format(len(exports), READ_GAP, then))
    out["warnings"] = [*out.get("warnings", []), TAKEN.format(len(exports))]
    return None, anchors_dropped(controls_taken(exports[0]) if taken else exports[0], doc), doc


def _all_paragraphs(doc: dict):
    """Every paragraph of a `documents.get`'s body, those of its tables' cells too, in order."""
    def walk(content):
        for el in content:
            if "paragraph" in el:
                yield el["paragraph"]
            for row in el.get("table", {}).get("tableRows", []):
                for cell in row.get("tableCells", []):
                    yield from walk(cell.get("content", []))
    return walk(doc.get("body", {}).get("content", []))


ADDED_ANCHOR = re.compile(r"^(#{1,6}[ \t].*?) \{#([^\s{}]+)\}[ \t]*$")


def same_export(fresh: str, export: str, taken: bool = False) -> bool:
    """Whether an export read again, as Google gives it, is the settled read's `export` (`read_doc`), which may have
    had the anchors Google adds to its headings taken off (`anchors_dropped`), and with `taken` its control
    characters (`controls_taken`)."""
    fresh = controls_taken(fresh) if taken else fresh
    return fresh == export or "{#" in fresh and \
        anchors_dropped(fresh, None, True) == anchors_dropped(export, None, True)


def controls_taken(export: str) -> str:
    """An export with no control character (CONTROL), so that md2gdoc never writes one into an md: R9 refuses an md
    that holds one, and only one a person typed should be refused (PT-088). Google's export gives a hard break in a
    code block or a table cell as a raw U+000B (the live run's W8, TB-001; the record's tool layer after D12, D21 and
    D22): in code it becomes a line break, the code block's indent and quote marks put before the line it starts, as
    the reader reads U+000B in code (`units`); elsewhere a space, as the reader folds it, and so does a form feed;
    every other one is taken out, as Google's import drops it from the md sent (CB-309 to CB-311 raw).

    Only for text md2gdoc writes into an md: what a state of rules 1 reads of the Doc (`read_doc`'s `taken`), the
    Doc's text the carry of `sync_b` and `pull_b` takes, the text `init --doc` writes. Google's export as the writer,
    its guards and the snapshot of a state of rules 2 read it is never changed, so a hard break the gdoc holds in a
    cell is kept by an edit beside it (`ControlsTaken` in tests/test_release_b.py)."""
    if not CONTROL.search(export):
        return export
    out, fence = [], None
    for line in export.split("\n"):
        m = re.match(r"^([ \t>]*)(`{3,}|~{3,})(.*)$", line)
        if m and (fence is None or m.group(2)[0] == fence[1][0] and len(m.group(2)) >= len(fence[1])
                  and not m.group(3).strip()):  # a close holds no info string
            fence = None if fence else (m.group(1), m.group(2))
            out.append(CONTROL.sub("", line.replace("\x0b", " ").replace("\x0c", " ")))
            continue
        line = line.replace("\x0b", "\n" + fence[0]) if fence else line.replace("\x0b", " ")
        out.append(CONTROL.sub("", line.replace("\x0c", " ")))
    return "\n".join(out)


def anchors_dropped(export: str, doc: dict | None, every: bool = False) -> str:
    """An export with the `{#slug}` Google's export adds to a heading that a link of the gdoc names by its id (the
    fourth live run's G5, both runs: `## **Alpha heading words** {#alpha-heading-words}`, the link exported
    `[Last line](#alpha-heading-words)`) taken off, where the gdoc's own text holds no `{#slug}`: so it is read as
    the heading the md holds, and never carried into it. A heading whose words end so in the gdoc keeps them, and
    without the `documents.get` the export is as Google gave it; with `every`, every such anchor is taken off."""
    if doc is None and not every or "{#" not in export:
        return export
    held = "" if every else "".join(e.get("textRun", {}).get("content", "") for p in _all_paragraphs(doc)
                                    for e in p.get("elements", []))
    lines, fence = export.split("\n"), None
    for n, line in enumerate(lines):
        m = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if m and (fence is None or line.lstrip().startswith(fence)):
            fence = None if fence else m.group(1)[:3]
            continue
        added = ADDED_ANCHOR.match(line) if fence is None else None
        if added and "{#" + added.group(2) + "}" not in held:
            lines[n] = added.group(1)
    return "\n".join(lines)


def doc_form(export: str, state: dict) -> str:
    """The Doc's text as the state compares it, footer and all, from a settled read's export: read with the fences
    of the file of the last sync, the stored `local`, and never with the file as it is now, whose edit of a fence
    would make an unchanged Doc read as changed (PD-005, cause 2). First with the fences of the snapshot itself:
    when the Doc reads as its snapshot so, it is unchanged but for what no Doc holds, and that reading is taken,
    so that a state whose `local` and `snapshot` give its fences other languages cannot make an unchanged Doc read
    as changed either: release 0.1.0's sync after an edit of the Doc leaves such a state (CB-006 tool D25), and
    its next sync then wrote the file anew without a fence's language."""
    as_was = normalize(export, state["snapshot"])
    if split_footer(as_was, state["doc_id"])[0] == state["snapshot"]:
        return as_was
    return normalize(export, state["local"])


def doc_holds(text: str) -> tuple:
    """A file's text (as `doc_view` gives it) with what no Doc holds of it taken out: its lines as `push_form` reads
    them, each closed fenced block at the margin one item of its code lines alone, its language and its spelling,
    backticks or tildes and how many, gone, since a push sends the block as code lines alone. Two texts equal so
    are read into the same blocks and lines, which is all `push_form` sends of them, so they give the same Doc, and a
    file's change between them is never a reason to write it. A fence never closed, or one in a list item, is sent as
    text, and its language with it. The blocks are kept apart from the text's lines, not marked by a fence line put
    back: two texts whose blocks differ never compare equal, as a four-backtick fence holding a ``` line, rewritten
    in three backticks, did when each fence became a bare ``` line."""
    lines = text.split("\n")
    out: list = []
    i = 0
    while i < len(lines):
        fence = _FENCE.match(lines[i])
        close = _find_close(lines, i + 1, fence.group(1)) if fence else None
        if close is not None:
            out.append(tuple(lines[i + 1:close]))
            i = close + 1
            continue
        out.append(lines[i])
        i += 1
    return tuple(out)


def cmd_pull(args, drive) -> int:
    md = Path(args.file)
    state = load_state(md)
    out = _out(args, md, state)
    text = read_group(md, state, missing_ok=True)
    if state.get("rules") == RULES_B:
        return pull_b(args, drive, md, state, out, text)
    if taking(md, state) is not None:  # the Doc may hold the file already, as Google's import gave it, or the Doc
        # may still be release 0.1.0's: never pulled, with --force or not
        out.update(doc_id=state["doc_id"], link=state["link"])
        return _finish(args, out, EXIT_MOVED, "refused_upgrade_unfinished", written=False,
                       errors=[f"pull refused: {unfinished(md, state)}"])
    local, file_footer = split_footer(normalize(text), state["doc_id"])
    want = footer_wanted(args, state, md)
    out.update(doc_id=state["doc_id"], link=state["link"])
    if local != state["local"] and not args.force and not args.dry_run:
        return _finish(args, out, EXIT_MOVED, "refused_file_changed", errors=[
            f"pull refused: {who(md, state)} changed since the last sync; sync, or pull --force to overwrite it"])
    d = drive(args.account, args.scope)
    code, export, _ = read_doc(args, out, d, state["doc_id"], "pull", taken=True)
    if code is not None:
        return code
    # The Doc's text as the snapshot was read (`doc_form`): so only a change made in the Doc reads as one, and a fence
    # the file alone changed does not (PD-005, cause 2).
    theirs, doc_footer = split_footer(doc_form(export, state), state["doc_id"])
    if (code := marks_held(args, out, md, state, theirs, _marks_at_sync(state), "pull")) is not None:
        return code
    # The Doc's changes carried onto the file's form; with --force, the Doc's text as it is, read with the file's
    # fences as they are now, so what no Doc holds, a fence's language, stays the file's, as release 0.1.0 kept it
    if args.force:
        theirs, doc_footer = split_footer(normalize(export, text), state["doc_id"])
    new = theirs if args.force else replay(state["snapshot"], theirs, state["local"])
    if (code := split_held(args, out, md, state, new, "pull")) is not None:
        return code
    footer = rules_1_label(footer_for(want, file_footer, doc_footer, md=md, link=state["link"],
                                      fresh=new != local))
    new_text = with_footer(new, footer)
    changes = diff(text, new_text, f"{md} (local)", f"{md} (Doc)")
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "pulled", diff=changes, written=False,
                       lines=[changes or f"{who(md, state)} already matches the Doc"])
    written = new_text != text and write_group(md, new_text, state)
    state.update(version=d.version(state["doc_id"]), snapshot=theirs, local=new)
    state.pop(PENDING, None)
    save_state(md, state)
    return _finish(args, out, EXIT_OK, "pulled", written=written, version=state["version"],
                   lines=[f"pulled {who(md, state)}: {'changed' if written else 'unchanged'}"])


def cmd_push(args, drive) -> int:
    if (code := control_refused(args, Path(args.file))) is not None:
        return code
    return _taking_over(args, drive, _push)


def _push(args, drive) -> int:
    md = Path(args.file)
    state = load_state(md)
    out = _out(args, md, state)
    text = read_group(md, state)
    out.update(doc_id=state["doc_id"], link=state["link"])
    if markers_left(text, state):
        return _finish(args, out, EXIT_CONFLICT, "markers", errors=[
            f"push refused: {who(md, state)} holds conflict markers from the last sync; resolve them first"])
    if state.get("rules") == RULES_B:
        return push_cmd_b(args, drive, md, state, out, text)
    local, _ = split_footer(normalize(text), state["doc_id"])
    want = footer_wanted(args, state, md)
    edits_only(args, state, md)  # remembered from this command on, whatever it goes on to write
    if local == state["local"]:
        return _finish(args, out, EXIT_OK, "nothing_to_push", pushed=False,
                       lines=[f"nothing to push: {who(md, state)} matches the last sync"])
    d = drive(args.account, args.scope)
    code, export, doc = read_doc(args, out, d, state["doc_id"], "push", taken=True)
    if code is not None:
        return code  # a push with a change would replace the whole Doc and drop the suggestion (PT-029)
    # The guard exports and compares every time: a matching Drive version is not proof (design.md, item 2). The
    # Doc's form is read as the snapshot was (`doc_form`), never with the file as it is now, whose edit of a fence
    # would make the unchanged Doc read as changed (PD-005, cause 2).
    doc_full = doc_form(export, state)
    theirs, doc_footer = split_footer(doc_full, state["doc_id"])
    if theirs != state["snapshot"]:
        return _finish(args, out, EXIT_MOVED, "refused_doc_changed", pushed=False, errors=[
            "push refused: the Doc changed since the last sync; pull or sync first"])
    new_doc = replay(doc_view(state["local"]), doc_view(local), theirs)
    # The write is planned against the Doc read with the file's fences as they are now, which the text to push holds:
    # read with the last sync's, a fence whose language the file changed would differ on a line the Doc cannot hold,
    # and force the whole replace. And when that reading, and not the other, is already the text to push, the file
    # changed only in what no Doc holds: nothing is written, and the state takes the file (as sync does).
    doc_now = normalize(export, text)
    shown = split_footer(doc_now, state["doc_id"])[0]
    if new_doc != theirs and (new_doc == shown or doc_holds(doc_view(local)) == doc_holds(doc_view(state["local"]))):
        if not args.dry_run:
            state.update(version=d.version(state["doc_id"]), snapshot=shown, local=local)
            state.pop(PENDING, None)
            save_state(md, state)
        return _finish(args, out, EXIT_OK, "nothing_to_push", pushed=False, lines=[
            f"nothing to push: the Doc already holds {who(md, state)}'s text; what changed is what a Doc cannot hold, "
            f"a fence's language or spelling"])
    footer = rules_1_label(footer_for(want, md=md, link=state["link"], fresh=True))
    if args.dry_run:
        changes = diff(state["local"], local, f"{md} (last sync)", f"{md} (local)")
        how = would_write(d, state["doc_id"], doc_now, with_footer(new_doc, footer), doc)
        if how["write"] == "replace" and edits_only(args, state, md):
            return _refused(args, out, md, "push", how["why"], diff=changes)
        return _finish(args, out, EXIT_OK, "pushed", pushed=False, diff=changes, **how, lines=[changes])
    return _write(args, out, md, with_footer(new_doc, footer), with_footer(local, footer), local, state, d, doc_now,
                  "pushed", doc, export)


def cmd_status(args, drive) -> int:
    md = Path(args.file)
    state = load_state(md)
    out = _out(args, md, state)
    text = read_group(md, state, missing_ok=True)
    as_read = state.get("rules") == RULES_B  # each side against its own last text as read (PD-005, R2)
    local = split_footer(text if as_read else normalize(text), state["doc_id"])[0]
    out.update(doc_id=state["doc_id"], link=state["link"], local_changed=local != state["local"])
    lines = [f"{who(md, state)}: {'changed' if out['local_changed'] else 'unchanged'} since the last sync"]
    # marker lines the file always held are its text and are not counted (`markers_left`)
    marked = sum(line == f"<<<<<<< {OURS}" for line in text.split("\n")) if markers_left(text, state) else 0
    waits = pending(state)
    if marked or waits:  # a conflict the last sync marked, in the file still or answered there (PD-004)
        left = bool(waits) and not marked and _divider_left(local, waits)
        out.update(markers=marked, resolved=not marked and not left)
        lines.append(f"{marked} conflict{'s' if marked > 1 else ''} marked in {who(md, state)}: remove the markers, "
                     f"keeping the lines you want, and sync" if marked else
                     f"{who(md, state)} holds a `=======` line the last sync's markers left: remove it, and sync"
                     if left else
                     f"the conflict the last sync marked has no markers left: the next sync sends what "
                     f"{who(md, state)} holds there to the Doc")
    if found := control_found(group_paths(md, state)):  # what the next sync, push or init refuses (PD-005, R9)
        said, clean = control_said(found)
        out.update(control=found)
        lines += [f"the next sync or push is refused: {said}", clean]
    if not as_read and (TAKE_OVER or taking(md, state) is not None):  # what the next sync does beyond release A's
        lines.append(next_take_over(md, state, args))
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "status", lines=lines)
    d = drive(args.account, args.scope)
    _, export, _ = read_doc(args, out, d, state["doc_id"], None, "nothing is written by status; run it again",
                            taken=not as_read)
    doc_text = split_footer(export if as_read else doc_form(export, state), state["doc_id"])[0]  # as sync reads it
    version = d.version(state["doc_id"])
    out.update(doc_changed=doc_text != state["snapshot"], version=version, version_at_sync=state["version"])
    lines.append(f"Doc {state['link']}: {'changed' if out['doc_changed'] else 'unchanged'}"
                 f" (version {state['version']} -> {version})")
    return _finish(args, out, EXIT_OK, "status", lines=lines)


def cmd_sync(args, drive) -> int:
    if (code := control_refused(args, Path(args.file))) is not None:
        return code
    return _taking_over(args, drive, _sync)


def _sync(args, drive) -> int:
    md = Path(args.file)
    state = load_state(md)
    out = _out(args, md, state)
    text = read_group(md, state)
    out.update(doc_id=state["doc_id"], link=state["link"])
    if markers_left(text, state):
        return _finish(args, out, EXIT_CONFLICT, "markers", errors=[
            f"sync refused: {who(md, state)} holds conflict markers from the last sync; resolve them first"])
    if state.get("rules") == RULES_B:
        # the group's files as the run found them, before any write of its, what a refusal puts back, whatever
        # attempt of the retry rule wrote them; the bytes the run last left in each (`lineage`), and the files a
        # person changed between two of its writes (`tainted`), which it never puts back (`_put_back`)
        args.found = {p: p.read_bytes() for p in group_paths(md, state) if p.is_file()}
        args.lineage, args.tainted = dict(args.found), set()
        for attempt in range(RETRIES + 1):  # PD-005, R1, the retry rule: a stale revision begins it again
            try:
                return sync_b(args, drive, md, state, out, text)
            except Stale:
                if attempt == RETRIES:
                    break
                state = load_state(md)
                text = read_group(md, state)
                out = {**_out(args, md, state), "doc_id": state["doc_id"], "link": state["link"]}
        return _finish(args, out, EXIT_MOVED, "refused_doc_changed", pushed=False, errors=[
            f"sync refused: the Doc changed while writing, {RETRIES + 1} times; nothing of the push was written, "
            f"run it again"])
    local, file_footer = split_footer(normalize(text), state["doc_id"])
    if (waits := pending(state)) and _divider_left(local, waits):
        return _finish(args, out, EXIT_CONFLICT, "markers", errors=[
            f"sync refused: {who(md, state)} holds a `=======` line the last sync's markers left; remove it first"])
    want = footer_wanted(args, state, md)
    edits_only(args, state, md)  # remembered from this command on, whatever it goes on to write
    d = drive(args.account, args.scope)
    code, export, doc = read_doc(args, out, d, state["doc_id"], "sync", taken=True)
    if code is not None:
        return code
    # The Doc's form is read as the snapshot was (`doc_form`), never with the file as it is now: a fence deleted or
    # broken in the file would change how the unchanged Doc reads, and an edit of the file alone would end in a
    # conflict (PD-005, cause 2; CB-001 tool F22).
    doc_full = doc_form(export, state)
    theirs, doc_footer = split_footer(doc_full, state["doc_id"])
    # After a sync that marked a conflict (PD-004): the file was written from the Doc's text of that sync, so that
    # text is the base, once the Doc's changes that merged then are put back where the file was restored to what it
    # was before them. The state keeps the old base until a sync completes.
    base, snapshot, steps, held = state["local"], state["snapshot"], [], local
    if waits := pending(state):
        for was, kept in waits["steps"]:
            local = put_back(was, kept, local)
        base, snapshot, steps = waits["local"], waits["snapshot"], waits["steps"]
    if (code := marks_held(args, out, md, state, theirs, _marks_at_sync({"snapshot": snapshot}), "sync")) is not None:
        return code
    version = d.version(state["doc_id"])
    file_changed, doc_changed = local != base, theirs != snapshot
    footer_ok = (file_footer is None) == (not want)  # the Doc's footer moves with its next write for a change
    if not file_changed and not doc_changed and footer_ok and local == held:
        if waits and not args.dry_run:  # every marked place holds the Doc's version: resolved, nothing to write
            state.update(version=version, snapshot=snapshot, local=base)
            del state[PENDING]
            save_state(md, state)
        return _finish(args, out, EXIT_OK, "in_sync", written=False, pushed=False,
                       lines=[f"in sync: neither {who(md, state)} nor the Doc changed since the last sync"])
    # The Doc's changes in the file's form, then the merge in that form; the two forms are never compared, so the
    # converter's own differences between the two texts of the last sync never read as a conflict.
    carried = replay(snapshot, theirs, base) if doc_changed else base
    if not file_changed:
        merged, conflicts = carried, 0
    elif not doc_changed:
        merged, conflicts = local, 0
    else:
        merged, conflicts = merge3(base, local, carried)
    if (code := split_held(args, out, md, state, merged, "sync")) is not None:
        return code
    footer = rules_1_label(footer_for(want, file_footer, doc_footer, md=md, link=state["link"],
                                      fresh=file_changed or doc_changed or local != held))
    if conflicts:
        changes = diff(held, merged, f"{md} (local)", f"{md} (merged, with markers)")
        places = f"conflict: {conflicts} place{'s' if conflicts > 1 else ''} changed differently on both sides"
        if getattr(args, "unattended", False):
            # Nobody is looking at the file when a schedule runs, so the markers are not written (PT-051): neither
            # side is touched, and the conflict is in the log line until a sync by hand writes both versions.
            return _finish(args, out, EXIT_CONFLICT, "conflict", conflicts=conflicts, written=False, pushed=False,
                           diff_file=changes, lines=[changes] if args.dry_run else [], errors=[
                               f"{places}; an unattended run writes neither {who(md, state)} nor the Doc: run "
                               f"`md2gdoc sync {md}` by hand, which writes both versions to the file between "
                               f"<<<<<<< {OURS} and >>>>>>> {THEIRS}"])
        if not args.dry_run:
            write_group(md, with_footer(merged, footer), state)
            state[PENDING] = {"local": carried, "snapshot": theirs, "base": _base_id(state),
                              "steps": _steps(steps, base, local, carried)}
            if marker_lines(text):  # marker lines the file held before this sync wrote its own: text (`markers_left`)
                state[PENDING]["markers"] = marker_lines(text)
            save_state(md, state)  # `local`, `snapshot` and `version` as they were: the base moves when a sync ends
        return _finish(args, out, EXIT_CONFLICT, "conflict", conflicts=conflicts, written=not args.dry_run,
                       pushed=False, diff_file=changes, lines=[changes] if args.dry_run else [], errors=[
                           f"{places}; {'would write' if args.dry_run else 'wrote'} both versions to "
                           f"{who(md, state)} between "
                           f"<<<<<<< {OURS} and >>>>>>> {THEIRS}; nothing pushed. Remove the markers, keeping "
                           f"the lines you want, and sync again"])
    new_doc = replay(doc_view(carried), doc_view(merged), theirs) if file_changed else theirs
    # The Doc is written for a change it would show, and takes or loses its footer then; never for the footer alone,
    # since a Doc-only change, a comment-only edit or an attached Doc would then write the Doc, by the whole replace
    # where a line forces it, with the comments that costs.
    # Nor for a change of the file the Doc cannot hold, a fence's language (CB-001 tool F27). After a change of the
    # file, the Doc is read again with the merged file's fences, as the text to write holds them: when that reading
    # is the text to write, nothing is written and it is the snapshot to keep; else the write is planned against it,
    # since against the reading with the last sync's fences a fence whose language the file changed would differ on
    # a line the Doc cannot hold, and force the whole replace.
    doc_now, shown = doc_full, theirs
    if file_changed:
        doc_now = normalize(export, merged)
        shown = split_footer(doc_now, state["doc_id"])[0]
    quiet = file_changed and doc_holds(doc_view(merged)) == doc_holds(doc_view(carried))
    doc_text = with_footer(new_doc, footer) if new_doc != shown and not quiet else doc_now
    if args.dry_run:
        diff_file = diff(with_footer(held, file_footer), with_footer(merged, footer), f"{md} (local)",
                         f"{md} (merged)")
        diff_doc = diff(doc_now, doc_text, f"{md} (Doc)", f"{md} (merged)")
        how = would_write(d, state["doc_id"], doc_now, doc_text, doc) if doc_text != doc_now else {}
        if how.get("write") == "replace" and edits_only(args, state, md):
            return _refused(args, out, md, "sync", how["why"], written=False, diff_file=diff_file, diff_doc=diff_doc)
        return _finish(args, out, EXIT_OK, "synced", written=False, pushed=False, diff_file=diff_file,
                       diff_doc=diff_doc, **how, lines=[diff_file or f"{md} would not change",
                                                 diff_doc or "the Doc would not change"])
    file_text = with_footer(merged, footer)
    out["written"] = file_text != text and write_group(md, file_text, state)
    if doc_text == doc_now:
        state.update(version=version, snapshot=shown, local=merged)
        state.pop(PENDING, None)
        save_state(md, state)
        return _finish(args, out, EXIT_OK, "synced", pushed=False, version=version,
                       lines=[f"synced {state['link']}: pulled, nothing to push"])
    # The push guard is `write_doc`'s: the settled read's revision on edits, one more export before a whole replace.
    return _write(args, out, md, doc_text, file_text, merged, state, d, doc_now, "synced", doc, export)


def _steps(steps: list, base: str, local: str, carried: str) -> list:
    """The `steps` a sync that marks a conflict keeps for `put_back`: the ones it read, and its own. `base`, `local`
    and `carried` are what its merge read: the base, the file and the Doc's text in the file's form."""
    kept = merge3(base, local, carried, OURS)[0]  # what the merge made, the file's own lines at each marked place
    # An earlier step takes what this merge took from the Doc, so a file restored to before that step gets the
    # Doc's line as it is now; and it loses what it would put back of a line the Doc has changed or dropped since
    # and this merge did not take, since the markers show that line, or the file's own lines stand in its place.
    gone = set(base.split("\n")) - set(carried.split("\n")) - {""}
    steps = [[was, _without(was, put_back(local, kept, older), gone)] for was, older in steps]
    # Kept only if a file answered with the Doc's version everywhere would come back from it as it is, and if it
    # holds no line more often than the file or the Doc did: where the texts do not line up that well, a restored
    # file is not told from a resolved one, and nothing is put back.
    answered = merge3(base, local, carried, THEIRS)[0]
    most = collections.Counter(local.split("\n")) | collections.Counter(carried.split("\n"))
    twice = any(line and n > most[line] for line, n in collections.Counter(kept.split("\n")).items())
    return steps if twice or put_back(local, kept, answered) != answered else steps + [[local, kept]]


def would_write(d, doc_id: str, old_text: str, text: str, doc: dict | None = None) -> dict:
    """What `write_doc` would do, for a dry run: the same plan, nothing sent; `doc` as there."""
    try:
        if doc is None:
            doc = d.get_doc(doc_id)
        return {"write": "edits", "requests": len(plan_edits(doc, old_text, normalize(text)))}
    except Fallback as e:
        return {"write": "replace", "why": e.args[0]}
    except Exception as e:
        if not docs_api_off(e):
            raise
        return {"write": "replace", "why": "docs_api"}


def _refused(args, out: dict, md: Path, verb: str, why: str, **fields) -> int:
    """The refusal of an edits-only file's whole replace (PT-052); nothing was sent to the Doc."""
    return _finish(args, out, EXIT_MOVED, "refused_replace", pushed=False, why=why, **fields, errors=[
        f"{verb} refused: this push needs a whole replace of the Doc ({why}), which gives every heading a new "
        f"link, and {state_path(md).name} says `edits_only`; docs/features.md, Which push writes what, says what "
        f"to do about each cause; or run again with --replace"])


def _write(args, out: dict, md: Path, doc_text: str, file_text: str, body: str, state: dict, d: Drive,
           old_doc: str, verb: str, doc: dict | None = None, export: str | None = None) -> int:
    """The write of push and sync: edits when the diff allows, else the whole replace with the comments carried,
    then the record; `old_doc` is the Doc's normalized export the guard just compared, footer and all, `doc_text`
    what the Doc is to hold in its own form, `file_text` the same in the file's form, which the whole replace sends,
    and `body` the file's form the state keeps as `local`; `doc` and `export` are the settled read's, for
    `write_doc`'s two guards."""
    try:
        wrote = write_doc(d, state["doc_id"], old_doc, doc_text, file_text, edits_only(args, state, md), doc, export)
    except Refused as e:
        return _refused(args, out, md, verb[:-2], e.args[0])
    except Moved:
        return _finish(args, out, EXIT_MOVED, "refused_doc_changed", pushed=False, errors=[
            "push refused: the Doc changed while syncing; run sync again" if verb == "synced" else
            "push refused: the Doc changed while writing; run it again"])
    except Exception as e:
        if "revision" not in str(e).lower():
            raise
        return _finish(args, out, EXIT_MOVED, "refused_doc_changed", pushed=False, errors=[
            f"{verb[:-2]} refused: the Doc changed while writing; run it again"])
    how = f"{wrote['requests']} edits" if wrote["write"] == "edits" else f"a whole replace ({wrote['why']})"
    if wrote.get("carried") or wrote.get("unplaced"):
        how += f", {wrote['carried']} comments put back"
        if wrote["unplaced"]:
            how += f", {len(wrote['unplaced'])} not placed (their text changed)"
    errors = [f"{len(wrote['unplaced'])} comments could not be put back; they stay in the Doc's comment list "
              f"without an anchor: {'; '.join(repr(t) for t in wrote['unplaced'])}"] if wrote.get("unplaced") else []
    sent = doc_view(file_text) if wrote["write"] == "replace" else doc_text
    return _record(args, out, md, body, split_footer(sent, state["doc_id"])[0], state, d, verb, how, errors, **wrote)


def _record(args, out: dict, md: Path, body: str, sent: str, state: dict, d: Drive, verb: str, how: str = "",
            errors: list[str] = (), left: str | None = None, **fields) -> int:
    """After a create or a write: read the Doc once more, a settled read as every other, and store what it now holds
    as the snapshot, beside the file's form `body` as `local`; the footer is in neither. `sent` is the text the
    Doc was given, so what the converter changed shows against it. `left` says what the command leaves behind when
    that read does not settle: the state file is then not written."""
    _, export, _ = read_doc(args, out, d, state["doc_id"], None, left or (
        f"the Doc was written and {state_path(md).name} was not, so the next sync reads both sides as changed and "
        f"merges them; run sync"), taken=True)
    snapshot, _ = split_footer(normalize(export, body), state["doc_id"])
    state.update(version=d.version(state["doc_id"]), snapshot=snapshot, local=body)
    state.pop(PENDING, None)  # a new base: what a conflict left to resolve was resolved against the old one
    save_state(md, state)
    lost = diff(sent, snapshot, f"{md} (sent)", f"{md} (Doc)")
    errors = [*errors, *marks_back(md, state, snapshot)]
    errors = [*errors] + ([f"the Doc holds a different text; `pull --force` would write it back (docs/features.md "
                           f"lists what the converter loses):\n{lost}"] if lost else [])
    return _finish(args, out, EXIT_OK, verb, pushed=True, doc_id=state["doc_id"], link=state["link"],
                   version=state["version"], converter_diff=lost, **fields,
                   lines=[f"{verb} {state['link']}" + (f" by {how}" if how else "")], errors=errors)


def marks_back(md: Path, state: dict, snapshot: str) -> list[str]:
    """After a write of a file group's Doc (`_record`, the take-over made at once, `_at_once`): the line that says the
    Doc came back with other file marks than the group's, `snapshot` its text after the write in the file's form;
    none where they are the group's or the file is no group."""
    came_back = [name for _, name in marks(snapshot)]
    if not state.get("files") or came_back == state["files"]:  # behind the join check: a line it did not foresee
        return []
    return [f"the Doc came back with other file marks than the group's ({_marks_differ(came_back, state['files'])}): "
            f"a line of a file reads as a file mark once through Google, and the next sync will refuse; reword that "
            f"line, then push"]


# ---- Release B's commands on a state of rules 2 (PD-005). The state file holds the file's body as the command read
# or wrote it, `local`, and the Doc's body as a settled read gave it, `snapshot`, the footer cut off each by R8's rule
# and nothing else computed (R2). The file changed if and only if its body differs from `local`, the Doc if and only
# if its body differs from `snapshot`: the two sides are never compared with each other, so a sync that changed
# nothing writes nothing and says so. A Doc's change is carried into the file's own lines by `carry_checked` (R5); a
# stretch it stops is written as one conflict, the rest carried; when both sides changed, the carried text and the
# file are merged by `merge_b`, as release A merges them (R7) but for units both sides added at one place, which it
# keeps apart; a place whose two versions read the same kept as the file has it. A file's change is written to the
# Doc by `push_b`, R6's writer (below). A state of rules 1 is synced by release A's paths, frozen; the take-over makes
# it one of rules 2, by R9's announced whole replace, where TAKE_OVER is on: at once, those paths not run, where a
# `sync` or `push` finds the Doc as its snapshot (`_at_once`), else after a run of them that ends in sync on both sides
# (`_take_over`); `init` makes rules 2 itself (`_init_b`, `_attach_b`). Where `avoid_whole_replace` is true, a run
# not given --replace is refused before either, since the take-over is a whole replace (`_unasked`, PT-089).
#
# A conflict, a stretch the carry stopped or a place both sides changed, is answered in the file as with release A
# (PD-004): `pending` holds the Doc's text in the file's lines, each marked place with the Doc's side, as the base
# the next sync compares the file with, so the Doc's side kept is no change, and the file's side kept or a third
# text written is a change that goes to the Doc. `steps` let a file put back to what it was before the conflict take
# the Doc's changes that merged without one (`_steps_b`).

TAKING = "taking_over"  # in a state file of rules 1 from the moment a take-over begins until it ends (`_take_over`)


def take_over(state: dict, text: str, export: str) -> None:
    """A state of rules 1 made one of rules 2 (PD-005, R9): its two texts become the file as the take-over sent it and
    the Doc as the settled read after that write gave it, the footer cut off each; the mark of a take-over begun goes
    with the same write of the state file."""
    state.update(rules=RULES_B, local=split_footer(text, state["doc_id"])[0],
                 snapshot=split_footer(export, state["doc_id"])[0])
    state.pop(PENDING, None)
    state.pop(TAKING, None)


def _comment_ok(c) -> bool:
    """Whether one comment of a take-over's mark is as `anchored_comments` wrote it, so it can be carried."""
    text = (str, type(None))
    return isinstance(c, dict) and all(isinstance(c.get(k), str) for k in ("id", "author", "content")) and \
        isinstance(c.get("anchored"), text) and isinstance(c.get("para"), text) and \
        (c.get("offset") is None or type(c.get("offset")) is int) and isinstance(c.get("replies"), list) and \
        all(isinstance(r, (list, tuple)) and len(r) == 2 and all(isinstance(x, str) for x in r) for r in c["replies"])


def taking(md: Path, state: dict) -> dict | None:
    """The mark a take-over writes into a state of rules 1 before it writes the Doc (`_take_over`), where one began
    and did not end: `text`, what it sends, the file as it was then, footer and all; `export_before`, the Doc's
    settled export before the write; `phase`, `write` until the Doc was written and read, then `carry`, with `export`,
    that read; `comments`, the open comments it carries over as `anchored_comments` read them before the write;
    `before`, the ids of every comment the Doc held then. None where there is none.

    A mark that cannot be read as written, damaged or of an unknown phase, is returned as one of the phase
    `unreadable`, with what of it can be read: its text where it holds one, the comments that are whole, and in
    `lost` how many are not. It is the same stop as a Doc changed in the gap (`changed_in_gap`): only
    `sync --replace` ends it (the review of the switch, the second pass: such a mark made every command raise)."""
    if TAKING not in state or state.get("rules") == RULES_B:
        return None  # the key's presence, not its value: `null` too is a mark that cannot be read
    mark = state[TAKING]
    if isinstance(mark, dict) and isinstance(mark.get("text"), str) and mark.get("phase") in ("write", "carry") \
            and isinstance(mark.get("export_before"), str) \
            and (mark["phase"] == "write" or isinstance(mark.get("export"), str)) \
            and isinstance(mark.get("comments"), list) and all(_comment_ok(c) for c in mark["comments"]) \
            and isinstance(mark.get("before"), list) and all(isinstance(i, str) for i in mark["before"]):
        return mark
    got = mark if isinstance(mark, dict) else {}
    comments = got.get("comments") if isinstance(got.get("comments"), list) else None
    before = got.get("before") if isinstance(got.get("before"), list) else []
    return {"phase": "unreadable", "text": got["text"] if isinstance(got.get("text"), str) else None,
            "comments": [c for c in comments or [] if _comment_ok(c)],
            "lost": sum(not _comment_ok(c) for c in comments) if comments is not None else None,
            "before": [i for i in before if isinstance(i, str)]}


def unfinished(md: Path, state: dict) -> str:
    """What `pull`, `status` and a dry run say of a take-over begun and cut short (`taking`); where its mark cannot
    be read, the one way out and its warning, as the stop says it (`changed_in_gap`)."""
    if (taking(md, state) or {}).get("phase") == "unreadable":
        return (f"an upgrade to md2gdoc 0.2.0's way of syncing was cut short, and its record in {state_path(md).name} "
                f"cannot be read; `md2gdoc sync --replace {md}` sends the file to the Doc, overwriting whatever was "
                f"changed in the Doc since the interrupted run: copy that out of the Doc first")
    return (f"an upgrade to md2gdoc 0.2.0's way of syncing was cut short after it began to write the Doc again from "
            f"{md}; `md2gdoc sync {md}` finishes it, from the file as it was then")


def next_take_over(md: Path, state: dict, args) -> str:
    """The line `status`, and a dry run of `sync` or `push` by release A's paths, add on a state of rules 1
    (`_taking_over`); a dry run of the take-over made at once says its own (`_at_once`), and one refused, the refusal
    (`_unasked`), which `status` says here as what the next sync does with the Docs API on, since it asks no Docs API
    before this line; a dry run after `_unasked` found the API off says so instead."""
    if taking(md, state) is not None:
        return unfinished(md, state)
    if getattr(args, "api_off", False):  # `_unasked` found the Docs API off: release A's paths, no upgrade
        return "not upgraded to md2gdoc 0.2.0's way of syncing: it needs the Docs API, which cannot read this Doc"
    if avoids_whole(state) and not getattr(args, "replace", False):  # `_unasked`; `status` asks no Docs API
        return (f"{'with the Docs API on, ' if args.command == 'status' else ''}the next sync is refused: "
                f"{unasked_upgrade(md, state)}")
    if edits_only(args, state, md):
        return (f"not upgraded to md2gdoc 0.2.0's way of syncing until `md2gdoc sync {md} --replace`, since "
                f"{state_path(md).name} or {CONFIG_FILE} says `edits_only` and the upgrade replaces the whole gdoc "
                f"once with {md} as it stands, comments put back")
    return (f"the next sync upgrades {who(md, state)} to md2gdoc 0.2.0's way of syncing: it replaces the whole gdoc "
            f"once with {who(md, state)} as it stands, comments put back; if the gdoc changed since the last sync, it "
            f"first merges that change as md2gdoc 0.1.0 did, which rewrites {who(md, state)} as Google exports it, and "
            f"prints the diff")


def _taking_over(args, drive, run) -> int:
    """`sync` or `push`, `run`, and where TAKE_OVER is on, R9's take-over (PD-005): on a state of rules 1 whose Doc
    reads as its snapshot, the take-over is made at once from the file as written, and release A's paths are not run
    (`_at_once`, R9's amendment of 2026-12-23). Else the command runs by release A's paths, its result held, not
    printed (`_finish`), with the diff of the file where they wrote it again (`_rewritten`); where it ends at exit 0,
    `_take_over` is tried, and the result is printed once, with what the take-over did or why it did not. A state of
    rules 2 runs as it is, and a dry run of release A's paths too, which on a state of rules 1 adds one line, the
    take-over the next sync makes. So a changed Doc is synced by release A's paths first, and the take-over follows in
    the same run once both sides are in sync; a conflict or a refusal leaves the state of rules 1 for the next run.

    A state of rules 1 holding the mark of a take-over begun (`taking`) is never synced by release A's paths: the Doc
    may hold the file already, as Google's import gave it, which they would read as a Doc change and pull. The run
    finishes the take-over (`_finish_take_over`), the file of that moment winning, since it was the text in sync, and
    the command then runs on the state of rules 2; a dry run says so and runs nothing.

    Where `avoid_whole_replace` is true, the default, a state of rules 1 holding no mark is refused before release A's
    paths run, exit 3, nothing written, but in a run given --replace, since the take-over is a whole replace
    (`_unasked`, PT-089)."""
    md = Path(args.file)
    try:
        state = load_state(md)
        rules, mark = state.get("rules"), taking(md, state)
    except SystemExit:
        state, rules, mark = None, None, None  # the command raises the same error itself
    if mark is not None and args.dry_run:
        out = {**_out(args, md, state), "doc_id": state["doc_id"], "link": state["link"]}
        return _finish(args, out, EXIT_OK, "upgrade_unfinished", written=False, pushed=False,
                       lines=[unfinished(md, state)])
    if mark is not None and getattr(args, "edits_only", False):  # the take-over's write is a whole replace
        out = {**_out(args, md, state), "doc_id": state["doc_id"], "link": state["link"]}
        return _finish(args, out, EXIT_MOVED, "refused_upgrade_unfinished", written=False, pushed=False, errors=[
            f"{'sync' if args.command == 'auto' else args.command} refused: an upgrade to md2gdoc 0.2.0's way of "
            f"syncing is unfinished, and it writes the whole Doc, which --edits-only does not allow; nothing written. "
            f"`md2gdoc sync {md}`, without --edits-only, finishes it"])
    if mark is not None:
        return _resumed(args, drive, run, md, state)
    if rules == RULES_B or state is None or not TAKE_OVER:
        return run(args, drive)
    if (code := _unasked(args, drive, md, state)) is not None:
        return code
    if (code := _at_once(args, drive, md, state)) is not None:
        return code
    try:
        before = read_group(md, state)
    except SystemExit:
        before = None  # the command raises the same error itself
    held: list = []
    args.held = held
    try:
        code = run(args, drive)
    finally:
        args.held = None
    if not held:
        return code
    out, code, reason, lines, errors, fields = held[-1]
    if args.dry_run:
        return _finish(args, out, code, reason, lines=[*lines, next_take_over(md, state, args)], errors=errors,
                       **fields)
    errors = [*errors, *_rewritten(md, state, before, code == EXIT_CONFLICT)]
    if code != EXIT_OK:
        return _finish(args, out, code, reason, lines=lines, errors=errors, **fields)
    try:
        more, wrong, taken = _take_over(args, out, md, drive)
    except BaseException:  # after the Doc was written again: the command's own result first, then the error
        if not args.json:
            for line in [*out.get("warnings", []), *errors]:
                print(line, file=sys.stderr)
            for line in lines:
                print(line)
        raise
    if taken.get("upgraded"):
        reason = "upgraded"
        fields = {**fields, "pushed": True}
    return _finish(args, out, code, reason, lines=[*lines, *more], errors=[*errors, *wrong], **{**fields, **taken})


def unasked_upgrade(md: Path, state: dict) -> str:
    """Why a state of rules 1 holding no mark is not upgraded unasked, and the two ways on (`_unasked`), as the
    refusal and `status` say it (PT-089, PLR-20261224-03)."""
    own = state_option(state, "avoid_whole_replace", (bool,)) is not None  # the state file's value comes first
    where = (f'`"avoid_whole_replace": false` in {state_path(md).name}' if own
             else f"`avoid_whole_replace: false` in {config_dir() / CONFIG_FILE}")
    return (f"{who(md, state)} is synced md2gdoc 0.1.0's way, and its upgrade replaces the whole gdoc once, which "
            f"md2gdoc does not do unasked while avoid_whole_replace is true. `md2gdoc sync --replace {md}` upgrades "
            f"it, first merging any gdoc change 0.1.0's way, which rewrites the md as Google exports it; or set "
            f"{where}, which also lets later syncs replace the whole gdoc in place of a refusal")


def _unasked(args, drive, md: Path, state: dict) -> int | None:
    """PT-089 (PLR-20261224-03, PG-04): on a state of rules 1 holding no mark, where `avoid_whole_replace` is true
    (`avoids_whole`) and the run is not given --replace, the refusal of the take-over's whole replace, made before
    release A's paths run: exit 3, reason `refused_upgrade`, a dry run too, nothing written, the md, the gdoc and the
    state file as they were, even one that `load_state` normalized again (`REFRESHED`, kept out of `_out` here so it is
    not saved). An `edits_only` file is refused too: release A's paths would write its md again in their form. None
    where the run goes on as before: given --replace, `avoid_whole_replace` false, conflict markers left in the md,
    which release A's paths refuse with their own words, as `_at_once` leaves them, and a Doc the Docs API cannot
    read (`_api_off`), which no take-over writes, so release A's paths sync it as they did, `args.api_off` telling
    `next_take_over` so; that one `documents.get` is the only call to Google before the refusal."""
    if getattr(args, "replace", False) or not avoids_whole(state):
        return None
    try:
        text = read_group(md, state)
    except SystemExit:
        text = None  # the refusal stands; a group that cannot be read is refused again once the run is asked for
    if text is not None and markers_left(text, state):
        return None
    if _api_off(drive(args.account, args.scope), state["doc_id"]):
        args.api_off = True
        return None
    out = {**_out(args, md, {k: v for k, v in state.items() if k != REFRESHED}), "doc_id": state["doc_id"],
           "link": state["link"]}
    verb = "sync" if args.command == "auto" else args.command
    return _finish(args, out, EXIT_MOVED, "refused_upgrade", written=False, pushed=False, errors=[
        f"{verb} refused, nothing written: {unasked_upgrade(md, state)}"])


def _at_once(args, drive, md: Path, state: dict) -> int | None:
    """R9's take-over made at once (PD-005, its amendment of 2026-12-23, PT-085): on a state of rules 1 holding no
    mark, where the settled read finds the Doc as its snapshot, so that only the file changed or neither side did,
    the Doc is written once from the file as written by the take-over's whole replace (`_begin_take_over`), and
    release A's paths are not run: they would write the file again in their normalized form, its escapes, a table's
    alignment, a hard break's trailing spaces and a nested list's indent changed, and write the Doc twice. Of the
    file only the footer is written, as release A's `sync` writes it (`footer_for`): `--no-footer` on `sync` takes it
    out of the file and is remembered. `push` writes none of the file, as there: `--no-footer` is remembered, but a
    file that holds a footer keeps it and the take-over sends it, so the next sync is not quiet, as release A's push
    and the take-over after it left it before. Where the file ends in its footer as written, only the footer's lines
    are written again, the blank lines above it kept. The read is the one the take-over writes against, and its guard
    the one more export `_take_over` reads; the Doc's file marks after the write are checked as `_record` checks them.
    A dry run says what it would do and writes nothing.

    Returns the exit code, or None where release A's paths run as before, and the take-over after them (`_take_over`)
    says why it is not made, where it is not: a conflict pending or markers left; a file group that cannot be joined,
    which their run refuses; an `edits_only` file but on a run given --replace; a Doc the Docs API cannot read; a
    pending suggestion, which their run refuses; a Doc changed since the last sync, which only they merge on a state
    of rules 1; and one more export other than the settled read, a person typing. A read that does not settle ends
    the command as their own read would, exit 1, nothing written."""
    try:
        text = read_group(md, state)
    except SystemExit:
        return None
    if pending(state) is not None or markers_left(text, state) or edits_only(args, state, md):
        return None
    doc_id = state["doc_id"]
    read = {**_out(args, md, {k: v for k, v in state.items() if k != REFRESHED}), "doc_id": doc_id,
            "link": state["link"]}
    d = drive(args.account, args.scope)
    _, export, doc = read_doc(args, read, d, doc_id, None, taken=True)  # as a state of rules 1 reads the Doc
    doc_body, doc_footer = split_footer(doc_form(export, state), doc_id)
    if doc is None or pending_suggestions(doc) or doc_body != state["snapshot"] or \
            not same_export(d.export(doc_id), export, True):
        return None
    out = {**_out(args, md, state), "doc_id": doc_id, "link": state["link"], "suggestions": 0}
    if warned := [*out.get("warnings", []), *read.get("warnings", [])]:
        out["warnings"] = warned
    want = footer_wanted(args, state, md)
    new = text
    if args.command != "push":  # release A's push never writes the file
        body, file_footer = split_footer(text, doc_id)
        fresh = split_footer(normalize(text), doc_id)[0] != state["local"]
        footer = rules_1_label(footer_for(want, file_footer, doc_footer, md=md, link=state["link"], fresh=fresh))
        if footer != file_footer:
            old, now = (with_footer("", f) if f is not None else None for f in (file_footer, footer))
            # the footer's lines alone where the file ends in them as written, the blank lines above them kept
            new = text[:len(text) - len(old)] + now if old and now and text.endswith(old) else with_footer(body, footer)
    name = who(md, state)
    if args.dry_run:
        changes = diff(text, new, f"{md} (local)", f"{md} (upgraded)")
        return _finish(args, out, EXIT_OK, "upgraded", written=False, pushed=False, write="replace",
                       why=WHOLE["take_over"], diff_file=changes, lines=[
                           f"would upgrade {name} to md2gdoc 0.2.0's way of syncing: it would replace the whole "
                           f"gdoc {state['link']} once with {name} as it stands, comments put back, and {name} "
                           f"{'would change in its footer alone:' if changes else 'would not change'}",
                           *([changes] if changes else [])])
    written = new != text and write_group(md, new, state)
    if written:
        text = read_group(md, state)
    more, wrong, taken = _begin_take_over(args, out, md, d, state, text, export)
    return _finish(args, out, EXIT_OK, "upgraded", written=written, pushed=True, lines=more,
                   errors=[*wrong, *marks_back(md, state, normalize(state["snapshot"]))], **taken)


def _rewritten(md: Path, state: dict, before: str | None, marked: bool = False) -> list[str]:
    """What a run of release A's paths on a state of rules 1 says after it wrote the file again (`_taking_over`): one
    line naming what their normalized form drops from it, and the diff of the body, the footer aside, so that what
    they changed can be put back (PD-005, R9's amendment of 2026-12-23); `marked`, a sync that wrote a conflict's
    markers, which the diff holds too and the line names. None where the body is as it was."""
    if before is None:
        return []
    try:
        after = read_group(md, state)
    except SystemExit:
        return []
    was, now = split_footer(before, state["doc_id"])[0], split_footer(after, state["doc_id"])[0]
    if was == now:
        return []
    return [f"{who(md, state)} was rewritten as md2gdoc 0.1.0 does, since it is not yet upgraded: as Google exports "
            f"it, which drops backslash escapes, a table's alignment and a hard break's trailing spaces, and indents a "
            f"nested list by 4 spaces. This diff holds every line that changed, the Doc's changes too where it changed"
            f"{' and the conflict the markers mark, which you answer as the line above says' if marked else ''}, "
            f"so you can put back what you want:\n{diff(was, now, f'{md} (before)', f'{md} (written)')}"]


def changed_in_gap(md: Path, verb: str, unreadable: bool = False) -> str:
    """The refusal of a run that finds a take-over cut short and the Doc changed since, or its mark unreadable
    (`_finish_take_over`): exit 3, nothing written, one way out."""
    why = (f"its record in {state_path(md).name} cannot be read" if unreadable else
           "the Doc may have been changed since")
    return (f"{verb} refused: the upgrade to md2gdoc 0.2.0's way of syncing was interrupted, and {why}; nothing "
            f"written. "
            f"`md2gdoc sync --replace {md}` sends the file to the Doc, overwriting whatever was changed in the Doc "
            f"since the interrupted run: copy that out of the Doc first")


def _resumed(args, drive, run, md: Path, state: dict) -> int:
    """A run on a state holding the mark of a take-over begun: the take-over finished, then the command on the state
    of rules 2 it leaves, the result printed once with both; or, the Doc changed since the take-over was cut short,
    exit 3, nothing written (`changed_in_gap`)."""
    out = {**_out(args, md, state), "doc_id": state["doc_id"], "link": state["link"]}
    d = drive(args.account, args.scope)
    more, wrong, taken = _finish_take_over(args, out, md, d, state, resumed=True)
    if taken.get("stopped"):
        return _finish(args, out, EXIT_MOVED, "refused_upgrade_changed", written=False, pushed=False,
                       errors=[changed_in_gap(md, "sync" if args.command == "auto" else args.command,
                                              taken["stopped"] == "unreadable")])
    held: list = []
    args.held = held
    try:
        code = run(args, drive)
    finally:
        args.held = None
    if not held:
        return code
    out2, code, reason, lines, errors, fields = held[-1]
    out2["warnings"] = [*out.get("warnings", []), *out2.get("warnings", [])]
    return _finish(args, out2, code, reason, lines=[*more, *lines], errors=[*wrong, *errors], **{**fields, **taken})


def _reads_as(export: str, text: str) -> bool:
    """Whether an export reads unit for unit as the text sent, as `_init_b`, the take-over and `_replace_b` check
    it: both read alike, front matter as the markdown it is to Google's import (FM-001 raw), so a file with front
    matter reads as itself (the review of the switch, the second pass)."""
    return [reading(u) for u in units(export, front_matter=False)[0]] == \
        [reading(u) for u in units(text, front_matter=False)[0]]


def _take_over(args, out: dict, md: Path, drive) -> tuple[list[str], list[str], dict]:
    """R9's take-over, where TAKE_OVER is on, after a `sync` or `push` of release A's paths that ended at exit 0, which
    run first where it is not made at once (`_at_once`): where
    both sides read as in sync by release A's rules, the Doc is written again from the file as written, by the
    announced whole replace, the comments carried over, and the state becomes rules 2. Not taken over, and the state
    stays rules 1, saying why: a file under `edits_only` but on a run given --replace; where the Docs API cannot be
    read (a state of rules 2 writes by it); while the Doc holds a pending suggestion, which the replace would drop;
    where a side changed since the last sync, or the read does not settle; and where one more export is not the
    settled read's, so a person typing then loses nothing. Returns the lines and the errors it adds to the command's
    result, and its fields.

    Before the Doc is written, the state file takes the mark `taking_over` (`taking`), with all a later run needs to
    finish the take-over, so that a run cut short anywhere after it is finished by the next, never synced by release
    A's paths, which would read the Doc's new text as a Doc change and pull it (the review of the switch: 98 of 200
    record rows changed the file at exit 0)."""
    state = load_state(md)
    if state.get("rules") == RULES_B:
        return [], [], {}
    text = read_group(md, state)
    if pending(state) is not None or markers_left(text, state):
        return [], [], {}
    doc_id = state["doc_id"]
    name = state_path(md).name
    if edits_only(args, state, md):
        return [f"not upgraded to md2gdoc 0.2.0's way of syncing: {name} says `edits_only`, and the upgrade replaces "
                f"the whole gdoc once with {who(md, state)} as it stands, comments put back; `md2gdoc sync {md} "
                f"--replace` allows it once, until then it is synced as md2gdoc 0.1.0 synced it"], [], {
            "upgraded": False}
    d = drive(args.account, args.scope)
    try:
        _, export, doc = read_doc(args, out, d, doc_id, None, "nothing was upgraded; the next sync tries again",
                                  taken=True)  # as a state of rules 1 reads the Doc
    except SystemExit as e:
        return [f"not upgraded to md2gdoc 0.2.0's way of syncing this time: {e.code}"], [], {"upgraded": False}
    if doc is None:  # short: the command's own warning above it says why the Docs API cannot read the Doc
        return ["not upgraded to md2gdoc 0.2.0's way of syncing: it needs the Docs API, which cannot read this Doc"
                ], [], {"upgraded": False}
    why = None
    if pending_suggestions(doc):
        why = "the Doc holds a pending suggestion, which the upgrade's whole replace would drop"
    elif split_footer(normalize(text), doc_id)[0] != state["local"]:
        why = f"{who(md, state)} changed since the last sync"
    elif split_footer(doc_form(export, state), doc_id)[0] != state["snapshot"]:
        why = "the Doc changed since the last sync"
    elif not same_export(d.export(doc_id), export, True):
        why = "the Doc changed while it was read"
    if why is not None:
        return [f"not upgraded to md2gdoc 0.2.0's way of syncing this time: {why}; the next sync tries again"], [], {
            "upgraded": False}
    return _begin_take_over(args, out, md, d, state, text, export)


def _begin_take_over(args, out: dict, md: Path, d, state: dict, text: str, export: str
                     ) -> tuple[list[str], list[str], dict]:
    """The take-over begun, by `_take_over` or made at once (`_at_once`): the mark `taking_over` written into the
    state, with the file `text` it sends and the Doc's open comments, from `export`, the settled read the take-over
    writes against; then its writes (`_finish_take_over`)."""
    resp = d.get_doc(state["doc_id"], comments=True)
    comments = anchored_comments(resp)
    state[TAKING] = {"text": text, "phase": "write", "export_before": export, "comments": comments,
                     "before": [c["commentId"] for c in resp.get("comments", [])]}
    save_state(md, state)
    return _finish_take_over(args, out, md, d, state)


def _finish_take_over(args, out: dict, md: Path, d, state: dict, resumed: bool = False
                      ) -> tuple[list[str], list[str], dict]:
    """The take-over's writes, from the mark the state holds (`taking`): the Doc written from the mark's text, the
    settled read after it kept in the mark with the phase `carry`, the comments carried over, and the state of rules 2
    written with the mark gone, in one write of the state file.

    Run again by a later run wherever one was cut short, reading the Doc first, so that a person's edit made in the gap
    is never written over: in phase `write`, a Doc whose export is still the one read before the write (`before`) is
    written; one that reads unit for unit as the text sent was written, and its export is kept; any other is a Doc
    changed since, or an import that reads otherwise than the file, which cannot be told apart, so nothing is written
    and the run stops (`stopped`, `changed_in_gap`). In phase `carry`, an export other than the one kept stops the
    same way, and so does a mark that cannot be read (`taking`). A run given --replace writes the Doc whatever it
    holds, from the mark's text, or the file as it is where the mark holds none: the way out. The carry runs
    again so that no comment is written twice (`carry_comments` with `before`); a comment added to the Doc since the
    mark, which the write would leave without its anchor, is carried too."""
    mark = taking(md, state)
    doc_id = state["doc_id"]
    name = state_path(md).name
    force = resumed and getattr(args, "replace", False)
    if mark["phase"] == "unreadable" and not force:
        return [], [], {"stopped": "unreadable"}
    lost = mark.pop("lost", 0)
    held = None  # how many comments the Doc holds, where the mark's record cannot be read: those still on their words
    if mark["phase"] == "unreadable":  # are carried from the Doc as it is, beside the comments the record holds whole
        resp = d.get_doc(doc_id, comments=True)
        whole = {c["id"] for c in mark["comments"]}
        held = len(resp.get("comments", [])) if lost != 0 else None  # said only where the record lost some
        copies = {_carried_note(c["content"], c["author"]) for c in mark["comments"]}  # an earlier try's
        mark["comments"] += [c for c in anchored_comments(resp)
                             if c["anchored"] and c["id"] not in whole and c["content"] not in copies]
        mark["before"] = sorted(set(mark["before"]) | {c["commentId"] for c in resp.get("comments", [])})
    if mark["phase"] == "unreadable":  # written back readable, so a cut of this run is finished as any other
        mark.update(phase="write", text=mark["text"] if mark["text"] is not None else read_group(md, state),
                    export_before="")
    state[TAKING] = mark
    text = mark["text"]
    sent = closed_text(text, doc_id)
    body, footer = split_footer(text, doc_id)  # as a version that did not close it sent it, under the old label
    unclosed = [text] + ([with_footer(body, sent_label(footer))] if footer is not None else [])
    left = f"the Doc was written again and {name} was not; the next sync finishes the upgrade"
    export = None
    if resumed and not force:
        _, now, _ = read_doc(args, out, d, doc_id, None, "nothing was written; run it again")
        if mark["phase"] == "carry":
            if now != mark["export"]:
                return [], [], {"stopped": True}
            export = now
        elif now != mark["export_before"]:
            if not any(_reads_as(now, x) for x in [sent, *unclosed]):  # written by a version that did not close it
                return [], [], {"stopped": True}
            export = now
    if export is None:
        if resumed:
            resp = d.get_doc(doc_id, comments=True)
            known = {c["id"] for c in mark["comments"]} | set(mark["before"])
            copies = {_carried_note(c["content"], c["author"]) for c in mark["comments"]}  # an earlier try's
            added = [c for c in anchored_comments(resp)
                     if c["id"] not in known and c["anchored"] and c["content"] not in copies]
            if added:
                mark["comments"] += added
                mark["before"] += [c["id"] for c in added]
                save_state(md, state)
        announce(args, out, f"a whole replace of the Doc: {WHOLE['take_over']}, from {who(md, state)} as "
                            f"{'it was when an earlier run began it' if resumed else 'written'}"
                            f"{_carrying(mark['comments'])}")
        d.update(doc_id, sent)
        _, export, _ = read_doc(args, out, d, doc_id, None, left)
    if mark["phase"] != "carry" or mark.get("export") != export:
        mark.update(phase="carry", export=export)
        save_state(md, state)
    moved = carry_comments(d, doc_id, mark["comments"], set(mark["before"]))
    take_over(state, text, export)
    state["version"] = d.version(doc_id)
    save_state(md, state)
    wrong = _uncarried(moved) + ([
        f"{name}'s record of the Doc's comments could not be read whole: of the {held} comments the Doc held, "
        f"{moved['carried']} were put back on the words they still stood on; the others could not be put back and "
        f"stay in its comment list without an anchor"] if held is not None else [])
    if not any(_reads_as(export, x) for x in [sent, *unclosed]):
        wrong.append(f"the Doc reads otherwise than the file after Google's import; `pull --force` would write it "
                     f"back (docs/features.md lists what the converter loses):\n"
                     f"{diff(sent, export, f'{md} (sent)', f'{md} (Doc)')}")
    began = (f"finished the upgrade of {who(md, state)} to md2gdoc 0.2.0's way of syncing, which an earlier run "
             f"began: " if resumed else f"upgraded {who(md, state)} to md2gdoc 0.2.0's way of syncing: ")
    n = moved.get("carried", 0)
    put = (f", its {n} comment{'' if n == 1 else 's'} put back" if n or moved.get("unplaced") else "") + (
        f", {len(moved['unplaced'])} not placed (on words the gdoc no longer holds, or on none)"
        if moved.get("unplaced") else "")
    return [f"{began}the gdoc {state['link']} was replaced once by {who(md, state)} as "
            f"{'it stood then' if resumed else 'it stands'}{put}, formatting made by hand in the gdoc lost; from now "
            f"on a sync writes only what was edited on either side, or says why it cannot"], wrong, {
        "upgraded": True, "version": state["version"],
        "upgrade": {"write": "replace", "why": WHOLE["take_over"], **moved}}


def _carrying(comments: list[dict]) -> str:
    """The announcement's word on the comments a whole replace is about to carry over (`carry_comments`)."""
    return f"; its {len(comments)} open comments are written again where their words still stand" if comments else ""


def _carried(moved: dict) -> str:
    """What became of the comments, in the line that says how the Doc was written, as release A's `_write` says it."""
    if not (moved.get("carried") or moved.get("unplaced")):
        return ""
    return f", {moved['carried']} comments put back" + (
        f", {len(moved['unplaced'])} not placed (on words the Doc no longer holds, or on none)" if moved["unplaced"]
        else "")


def _uncarried(moved: dict) -> list[str]:
    return [f"{len(moved['unplaced'])} comments could not be put back; they stay in the Doc's comment list without "
            f"an anchor: {'; '.join(repr(t) for t in moved['unplaced'])}"] if moved.get("unplaced") else []


def doc_answered(text: str) -> str:
    """A text holding conflicts, each answered with its Doc's side: the lines below `=======`, the file's above it
    gone. It is the Doc's text in the file's lines, the base the next sync compares the file with (PD-004), so the
    side a person keeps of a conflict is a change the next sync sends, and the Doc's side taken is none."""
    out, side = [], 0
    for line in text.split("\n"):
        if line == f"<<<<<<< {OURS}":
            side = 1
        elif side == 1 and line == "=======":
            side = 2
        elif side and line.startswith(f">>>>>>> {THEIRS}"):
            side = 0
        elif side != 1:
            out.append(line)
    return "\n".join(out)


def file_answered(text: str) -> str:
    """A text holding conflicts, each answered with its file's side: the lines above `=======` (the first one, where
    a stop's block holds several), the Doc's below it gone. It is what the merge made of the file with the Doc's
    changes that merged without a conflict, the `kept` of `put_back`."""
    out, side = [], 0
    for line in text.split("\n"):
        if line == f"<<<<<<< {OURS}":
            side = 1
        elif side == 1 and line == "=======":
            side = 2
        elif side and line.startswith(f">>>>>>> {THEIRS}"):
            side = 0
        elif side != 2:
            out.append(line)
    return "\n".join(out)


def _tightened(marked: str | None, theirs: str) -> str | None:
    """A stop's marked text (`Conflict.marked`) with each blank line of a Doc's side taken out where the Doc's own
    text holds the two lines around it side by side: the carry writes a stopped stretch's units apart, so two items
    of a tight list the Doc changed read, kept, as a loose list, and the next sync's base held the blank line (the
    ninth repair, item 3). The two lines are found in the Doc's text by their place, each line of the marked text
    looked for after the last one found, never by their text alone (the tenth repair, item 3): two paragraphs of
    the Doc whose lines stood side by side elsewhere in the Doc were joined. The carry itself is the simulation's
    (`OneCarry`) and stays as it is."""
    if marked is None:
        return None
    t = theirs.split("\n")
    out, side, q, last = [], 0, 0, None  # q: where the next line is looked for; last: the Doc side's line found
    for line in marked.split("\n"):
        if line == f"<<<<<<< {OURS}":
            side = 1
        elif side == 1 and line == "=======":
            side, last = 2, None
        elif side and line.startswith(f">>>>>>> {THEIRS}"):
            side = 0
        elif line.strip() and side != 1:
            k = next((i for i in range(q, len(t)) if t[i] == line), None)
            if side == 2 and k is not None and last is not None and k == last + 1 and len(out) > 1 and \
                    out[-1] == "" and out[-2].strip():
                out.pop()
            if k is not None:
                q = k + 1
            last = k if side == 2 else None
        out.append(line)
    return "\n".join(out)


def _taken_back(was: str, new: str, gone: set[str]) -> str:
    """`_without` for rules 2 (the ninth repair, item 3): `new`, an edit of `was`, with each change that wrote a line
    of `gone` taken back, the changes read as `merge_b` reads them (`_hunks`), from the start or from the end,
    whichever changes fewer lines and then keeps more changes one line for one; a diff that read a line changed as
    one deleted and one put in further on dropped a line of the file. Should a line then stand more often than
    either text holds it, nothing is put back: `was`."""
    a, c = was.split("\n"), new.split("\n")
    hs = min((_hunks(a, c), _hunks(a, c, True)), key=lambda hs: (
        sum(h[1] - h[0] + len(h[2]) for h in hs), sum(h[1] - h[0] != len(h[2]) for h in hs)))
    out, p = [], 0
    for i1, i2, lines, _ in hs:
        out += a[p:i1] + (a[i1:i2] if gone.intersection(lines) else lines)
        p = i2
    out += a[p:]
    most = collections.Counter(a) | collections.Counter(c)
    return was if any(x and n > most[x] for x, n in collections.Counter(out).items()) else "\n".join(out)


def _steps_b(steps: list, base: str, local: str, merged: str) -> list:
    """`_steps` for a state of rules 2, from the text the command wrote, `merged`, and not from a merge again: the
    file's side of each marked place is what that text holds above `=======`, a stopped stretch's included, which a
    merge of `base`, `local` and the Doc's text cannot know, since only the carry stopped it. So a file whose marked
    places keep the file's side is a change of the file there, which the next sync sends to the Doc (PD-005, R5),
    and not a file restored to before the conflict, which takes the Doc's changes again."""
    kept, answered = file_answered(merged), doc_answered(merged)
    gone = set(base.split("\n")) - set(answered.split("\n")) - {""}
    steps = [[was, _taken_back(was, put_back(local, kept, older), gone)] for was, older in steps]
    most = collections.Counter(local.split("\n")) | collections.Counter(answered.split("\n"))
    twice = any(line and n > most[line] for line, n in collections.Counter(kept.split("\n")).items())
    return steps if twice or put_back(local, kept, answered) != answered else steps + [[local, kept]]


class Unmarkable(Exception):
    """A conflict whose markers would not read back as written (PT-066 step 3, release B part 2a, the eighth repair,
    I5): a line of a side's own text that `file_answered` and `doc_answered` would take for a marker line, inside a
    conflict or around it. The command refuses, exit 2, and writes nothing; `line` is that line, or None where no
    side holds one and the markers still do not read back as the merge's two views (the ninth repair, item 4: the
    refusal then names no line, never a made-up one)."""

    def __init__(self, line: str | None):
        super().__init__(line)
        self.line = line


def _marker_like(line: str) -> bool:
    """A line the readers of a marked text take for a marker line inside a conflict."""
    return line in (f"<<<<<<< {OURS}", "=======") or line.startswith(f">>>>>>> {THEIRS}")


def _badly_marked(text: str) -> str | None:
    """The first line of a marked text that leaves its conflicts other than one `<<<<<<<` line, one `=======` line and
    one `>>>>>>>` line each, in that order, or None: a side's own line that reads as a marker line closes a conflict
    early, splits it twice, or opens one inside another."""
    depth = 0
    for line in text.split("\n"):
        if line == f"<<<<<<< {OURS}":
            if depth:
                return line
            depth = 1
        elif line == "=======" and depth:
            if depth == 2:
                return line
            depth = 2
        elif line.startswith(f">>>>>>> {THEIRS}"):
            if depth != 2:
                return line
            depth = 0
    return f"<<<<<<< {OURS}" if depth else None


NEAR_LINE = 0.6  # how alike two lines of a stretch both sides hold must be for `_hunks` to read one as the other
NEAR_MOST = 400  # the most pairs of lines `_hunks` compares in one stretch


def _hunks(a: list[str], x: list[str], back: bool = False, loose: list | None = None) -> list[list]:
    """The changes of `x` against the base `a`, each [start, end, lines, where in x]: the base's lines start to end
    replaced by `lines`. The two texts are lined up by their lines with words first, so a blank line never decides
    which unit is which; then, in each stretch between, a line of one is read as the other's line most like it
    (`NEAR_LINE`), so a paragraph deleted and the next one changed is not read as the first changed into the second;
    lines with words on both sides with none alike are one change, and the blank lines are lined up last. A stretch
    replaced by as many lines is one change per line that differs, so two sides that change neighbouring lines of
    one unit change different lines, which `merge3` merges too. `back` reads the two texts from their ends, which
    lines up lines a diff may line up two ways the other way. `loose`, a list, takes each stretch (base start, end,
    start and end in x) whose near pairing could read another base line as the one changed (the twelfth repair)."""
    if back:
        turned: list = []
        got = sorted(([len(a) - i2, len(a) - i1, lines[::-1], len(x) - j - len(lines)]
                      for i1, i2, lines, j in _hunks(a[::-1], x[::-1], loose=turned)), key=lambda h: (h[0], h[1]))
        if loose is not None:
            loose += [(len(a) - p2, len(a) - p1, len(x) - q2, len(x) - q1) for p1, p2, q1, q2 in turned]
        return got
    out: list[list] = []

    def gap(p1: int, p2: int, q1: int, q2: int) -> None:
        if a[p1:p2] == x[q1:q2]:
            return
        ka, kx = [k for k in range(p1, p2) if a[k].strip()], [k for k in range(q1, q2) if x[k].strip()]
        if ka and kx and len(ka) * len(kx) <= NEAR_MOST:
            ratios = {(i, j): difflib.SequenceMatcher(None, a[i], x[j], autojunk=False).ratio() for i in ka
                      for j in kx}
            best = max(((r, -i, -j) for (i, j), r in ratios.items()), default=(0.0, 0, 0))
            if best[0] >= NEAR_LINE:
                i, j = -best[1], -best[2]
                if loose is not None and len(ka) > len(kx) and any(r >= NEAR_LINE and k == j and h != i
                                                                   for (h, k), r in ratios.items()):
                    loose.append((p1, p2, q1, q2))
                gap(p1, i, q1, j)
                out.append([i, i + 1, [x[j]], j])
                gap(i + 1, p2, j + 1, q2)
                return
        if ka and kx:  # lines with words on both sides, none like another: one change, but the blank lines at its ends
            while p1 < p2 and q1 < q2 and a[p1] == x[q1]:
                p1, q1 = p1 + 1, q1 + 1
            while p2 > p1 and q2 > q1 and a[p2 - 1] == x[q2 - 1]:
                p2, q2 = p2 - 1, q2 - 1
            if p2 - p1 != q2 - q1:
                out.append([p1, p2, x[q1:q2], q1])
                return
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a[p1:p2], x[q1:q2], autojunk=False).get_opcodes():
            i1, i2, j1, j2 = i1 + p1, i2 + p1, j1 + q1, j2 + q1
            if tag == "replace" and i2 - i1 == j2 - j1:
                out.extend([i1 + k, i1 + k + 1, [x[j1 + k]], j1 + k] for k in range(i2 - i1) if a[i1 + k] != x[j1 + k])
            elif tag != "equal":
                out.append([i1, i2, x[j1:j2], j1])

    wa, wx = [k for k, y in enumerate(a) if y.strip()], [k for k, y in enumerate(x) if y.strip()]
    p = q = 0
    for i, j, n in difflib.SequenceMatcher(None, [a[k] for k in wa], [x[k] for k in wx],
                                           autojunk=False).get_matching_blocks():
        for t in range(n):
            gap(p, wa[i + t], q, wx[j + t])
            p, q = wa[i + t] + 1, wx[j + t] + 1
    gap(p, len(a), q, len(x))
    return sorted(out, key=lambda h: (h[0], h[1]))


def _meet(h, k) -> bool:
    """Whether two changes of the two sides, or two stretches of the base, touch: they share a base line, both put
    lines in at one place, one puts lines in inside the stretch the other replaces, or the two stretches stand side
    by side, unless both replace one line by one line (`merge3` merges a chunk line by line where every side keeps
    its length): two items deleted side by side, one by each, is a conflict, as `merge3` makes it. Lines put in at
    the edge of the other's stretch do not touch it, since where they go is plain: before it or after it. Each is
    (start, end, lines) or (start, end, whether it is one line for one)."""
    (i1, i2), (k1, k2) = h[:2], k[:2]
    if i1 == i2 and k1 == k2:
        return i1 == k1
    if i1 == i2:
        return k1 < i1 < k2
    if k1 == k2:
        return i1 < k1 < i2
    if i2 == k1 or k2 == i1:
        return not (_even(h) and _even(k))
    return i1 < k2 and k1 < i2


def _even(h) -> bool:
    return h[2] is True or type(h[2]) is list and h[1] - h[0] == len(h[2]) == 1


def _slides(a: list[str], h: list, lo: int, hi: int) -> list[list]:
    """The other places, between the base positions lo and hi, of a change that only puts lines in or only deletes,
    which give the same text: lines put in after a line equal to their last are the same as that line's copy put in
    before it, and so for a delete. Nearest first. A diff picks one of them; the other side's diff may pick another."""
    i1, i2, lines, j = h
    got = []
    for step in (-1, 1):
        s, e, put, q = i1, i2, list(lines), j
        while True:
            if lines and i1 == i2 and step < 0 and s > lo and a[s - 1] == put[-1]:
                s, e, put, q = s - 1, e - 1, [a[s - 1]] + put[:-1], q - 1
            elif lines and i1 == i2 and step > 0 and s < hi and a[s] == put[0]:
                s, e, put, q = s + 1, e + 1, put[1:] + [a[s]], q + 1
            elif not lines and step < 0 and s > lo and a[s - 1] == a[e - 1]:
                s, e, q = s - 1, e - 1, q - 1
            elif not lines and step > 0 and e < hi and a[s] == a[e]:
                s, e, q = s + 1, e + 1, q + 1
            else:
                break
            got.append([s, e, put, q])
    return sorted(got, key=lambda g: abs(g[0] - i1))


def _changes(a: list[str], b: list[str], c: list[str]) -> list[list]:
    """The file's changes and the Doc's against the base (`_hunks`), each [side, start, end, lines, where in the
    file, where in the Doc]: side 1 the file's, 2 the Doc's, 0 a change both made alike, which is one. A diff
    picks one of the readings of a text that say the same, a line moved up or the lines past it moved down: each
    side is read from its start and from its end, and of the readings that change the fewest lines, the two whose
    changes touch (`_meet`) the fewest are kept, the first of them where they tie (`_lined` lines each pair up).
    Sorted by their place in the base. Where a side's near pairing could read another base line of a stretch as
    the one changed (`_hunks`' `loose`) and the other side changes a line of that stretch, the stretch is one change
    of that side, so the two touch (the twelfth repair: a delete undone where `merge3` conflicts)."""
    best = None
    for fb, db in ((False, False), (True, False), (False, True), (True, True)):
        loose: dict = {1: [], 2: []}
        f, d = _hunks(a, b, fb, loose[1]), _hunks(a, c, db, loose[2])
        size = sum(h[1] - h[0] + len(h[2]) for h in f + d)
        _lined(a, f, d)
        same = {(h[0], h[1], tuple(h[2])) for h in d}
        touch = (size, sum(_meet(h, o) for h in f if (h[0], h[1], tuple(h[2])) not in same for o in d))
        if best is None or touch < best[0]:
            best = (touch, f, d, loose)
    _, f, d, loose = best
    for mine, other, x, stretches in ((f, d, b, loose[1]), (d, f, c, loose[2])):
        for p1, p2, q1, q2 in sorted(stretches, key=lambda s: s[0] - s[1]):  # the widest first
            inner = [h for h in mine if p1 <= h[0] <= h[1] <= p2]
            made, q = [], p1
            for h in sorted(inner, key=lambda h: (h[0], h[1])):
                made += a[q:h[0]] + h[2]
                q = h[1]
            if len(inner) < 1 or made + a[q:p2] != x[q1:q2] or not any(
                    a[i].strip() for o in other for i in range(max(p1, o[0]), min(p2, o[1]))):  # a line it changed
                continue
            mine[:] = [h for h in mine if h not in inner] + [[p1, p2, x[q1:q2], q1]]
            mine.sort(key=lambda h: (h[0], h[1]))
    both = {(h[0], h[1], tuple(h[2])): h[3] for h in d}
    out = [[0 if (h[0], h[1], tuple(h[2])) in both else 1, h[0], h[1], h[2], h[3],
            both.get((h[0], h[1], tuple(h[2])))] for h in f]
    mine = {(h[0], h[1], tuple(h[2])) for h in f}
    out += [[2, h[0], h[1], h[2], None, h[3]] for h in d if (h[0], h[1], tuple(h[2])) not in mine]
    return sorted(out, key=lambda h: (h[1], h[2], h[0]))


def _lined(a: list[str], f: list, d: list) -> None:
    """The two sides' changes (`_hunks`) lined up with each other, in place: a stretch replaced by more lines where
    the other side put the last or first of them in at its edge is that put in and the rest, as the other side's
    diff reads it; a change that touches one of the other side's moved to another of its places (`_slides`) where it
    touches none, or is the other's own."""
    for mine, other in ((f, d), (d, f)):
        for k in range(len(mine) - 1, -1, -1):
            i1, i2, lines, j = mine[k]
            for o in other:
                n = len(o[2])
                if i1 < i2 and o[0] == o[1] and 0 < n < len(lines):
                    if o[0] == i2 and lines[-n:] == o[2]:
                        mine[k:k + 1] = [[i1, i2, lines[:-n], j], [i2, i2, lines[-n:], j + len(lines) - n]]
                    elif o[0] == i1 and lines[:n] == o[2]:
                        mine[k:k + 1] = [[i1, i1, lines[:n], j], [i1, i2, lines[n:], j + n]]
                    else:
                        continue
                    break
    for mine, other in ((f, d), (d, f)):
        for k, h in enumerate(mine):
            if any(h[:3] == o[:3] for o in other) or not any(
                    _meet(h, o) and not (h[0] == h[1] == o[0] == o[1]) for o in other):
                continue
            for v in _slides(a, h, mine[k - 1][1] if k else 0, mine[k + 1][0] if k + 1 < len(mine) else len(a)):
                if any(v[:3] == o[:3] for o in other) or not any(_meet(v, o) for o in other):
                    mine[k] = v
                    break


def _crossed(groups: list, moves: dict) -> list:
    """The groups with two moves that cross made one conflict: a line with words one side deletes at one place and
    puts in at another (`_moves`), and a line the other side so moves, each line as the base and both sides hold it
    (the caller's choice, the tenth repair), each moved past the other, each line's base place inside the other's
    stretch from one place to the other (the file moves a below b, the Doc b above a), or the two stretches
    interleaving (two swaps that share a line): no order of the two texts keeps both. A move inside the stretch of
    the other, its ends apart from the other's, which only one side changes the order of, does not cross. Two moves
    of one line, a change of both their halves, are `merge_b`'s rule on a line both sides moved: a conflict at each
    place."""
    joined = [(min(m[0], n[0]), max(m[1], n[1]), m[2] | n[2]) for m in moves[1] for n in moves[2] if _cross(m, n)]
    for lo, hi, ks in joined:
        gs = [k for k, g in enumerate(groups) if set(g["hs"]) & ks or lo <= g["lo"] and g["hi"] <= hi]
        if not gs:
            continue
        groups = _closed([g for k, g in enumerate(groups) if k not in gs] + [
            {"lo": min(lo, *(groups[k]["lo"] for k in gs)), "hi": max(hi, *(groups[k]["hi"] for k in gs)),
             "hs": sorted(x for k in gs for x in groups[k]["hs"]), "conflict": True, "even": False}])
    return groups


def _cross(m, n) -> bool:
    """Whether two moves of the two sides (`_moves`) cross, as `_crossed` reads them."""
    return (m[0] <= n[6] < m[1] and n[0] <= m[6] < n[1] or m[0] < n[0] < m[1] < n[1] or
            n[0] < m[0] < n[1] < m[1]) and not m[2] & n[2]


def _crossed_wider(groups: list, moves: dict) -> list | None:
    """The groups with two moves that cross, but not as `_crossed` reads a cross, a line of one edited by a side
    or one `_near` its line put in, made one conflict where a change of either is in a conflict already (P2 of the
    tenth repair: nearness only widens a conflict there): the file moves P0 below a list and edits P2, the Doc
    moves P2 above the list, a conflict at P2, and the Doc's side kept held P2 above P0, an order no side made.
    None where no such pair is in a conflict and apart from the other."""
    at = {k: n for n, g in enumerate(groups) for k in g["hs"]}
    for m in moves[1]:
        for n in moves[2]:
            gs = {at[k] for k in m[2] | n[2]}
            if len(gs) > 1 and any(groups[g]["conflict"] for g in gs) and _cross(m, n):
                return _crossed(groups, {1: [m], 2: [n]})
    return None


NEAR_MOVES = 40000  # the most pairs of a deleted and a put-in line `_moves` compares by `_near` in one merge


def _near(x: str, y: str) -> bool:
    """Whether two lines are one line, changed or not, for the rules on moves: equal, or alike by `NEAR_LINE`, the
    ratio `_hunks` reads a line changed in place by, and sharing a word of two characters or more, so that lines
    alike only by their markup and their numbering (`| L0 delta | c0 |`, `| L1 romeo | c1 |`) are not one. The
    first test past equality is a bound of the ratio that costs no comparison."""
    if x == y:
        return True
    if 2 * min(len(x), len(y)) < NEAR_LINE * (len(x) + len(y)):
        return False
    if not {w for w in re.findall(r"\w\w+", x)} & set(re.findall(r"\w\w+", y)):
        return False
    m = difflib.SequenceMatcher(None, x, y, autojunk=False)
    return m.quick_ratio() >= NEAR_LINE and m.ratio() >= NEAR_LINE


def _moves(a: list[str], hs: list) -> dict:
    """Each side's moves (1 the file's, 2 the Doc's): a line with words that a change of that side, or one both
    made, takes out of the base and another such change puts in, one of the two the side's own, the same line or
    one `_near` it, so a unit moved and edited on the way is a move, and a unit split or joined on the way is one by
    its lines; as (the first base place of the two, the last, the two changes' indexes, the line put in, the index
    of the change that takes it out, of the one that puts it in, the line's base place). The lines a side's
    changes take out and put in are paired one for one: equal lines of one change (a line kept), then equal lines
    of two (a move), then lines `_near` each other, the most alike first, of one change first where two tie (a line
    edited in place, or a move edited on the way); so a diff that reads one line as another changed in place, the
    next unit's line, cannot hide a move of that line, nor can near-equal paragraphs pair across. Past
    `NEAR_MOVES` pairs left the near lines are not paired."""
    moves: dict = {1: [], 2: []}
    for s in (1, 2):
        ks = [k for k, h in enumerate(hs) if h[0] in (0, s)]
        out = [(k, a[i], i) for k in ks for i in range(hs[k][1], hs[k][2]) if a[i].strip()]
        put = [(k, y) for k in ks for y in hs[k][3] if y.strip()]
        left, free = set(range(len(out))), set(range(len(put)))
        by_text: dict = collections.defaultdict(list)
        for n, (_, y) in enumerate(put):
            by_text[y].append(n)

        def paired(i: int, n: int) -> None:
            left.discard(i)
            free.discard(n)
            k, j = out[i][0], put[n][0]
            if j != k:
                lo, hi = sorted((hs[k][1], hs[j][1]))
                moves[s].append((lo, max(hi, hs[k][2], hs[j][2]), {k, j}, put[n][1], k, j, out[i][2]))

        def may(i: int, n: int) -> bool:  # a line put in by another change: one of the two the side's own
            return put[n][0] == out[i][0] or s in (hs[out[i][0]][0], hs[put[n][0]][0])
        for across in (False, True):  # equal lines: of one change, then of two
            for i in sorted(left):
                n = next((n for n in by_text.get(out[i][1], ()) if n in free and (put[n][0] != out[i][0]) == across
                          and may(i, n)), None)
                if n is not None:
                    paired(i, n)
        if len(left) * len(free) <= NEAR_MOVES:  # near lines, the most alike first, of one change first where tied
            near = sorted((-difflib.SequenceMatcher(None, out[i][1], put[n][1], autojunk=False).ratio(),
                           put[n][0] != out[i][0], i, n) for i in left for n in free
                          if may(i, n) and _near(out[i][1], put[n][1]))
            for _, _, i, n in near:
                if i in left and n in free:
                    paired(i, n)
    return moves


def _halved(groups: list, moves: dict) -> list | None:
    """The groups with each move made whole: where one of a move's two changes is in a conflict and the other is
    not, the other's group a conflict too, so a side taken keeps the line once, never deletes it at one place and
    leaves it out at the other. None where no move is halved."""
    at = {k: n for n, g in enumerate(groups) for k in g["hs"]}
    halved = {n for ms in moves.values() for m in ms for n in {at[k] for k in m[2]}
              if not groups[n]["conflict"] and any(groups[at[k]]["conflict"] for k in m[2])}
    if not halved:
        return None
    return [dict(g, conflict=True) if n in halved else g for n, g in enumerate(groups)]


def _closed(groups: list[dict]) -> list[dict]:
    """The groups of changes with every two whose stretches of the base touch (`_meet`) made one, in order; but a
    table of the atomic rule (`_atomic`, "atomic") and a change that only stands beside it stay apart, as the
    changes that make the table one place are in its group already (the eighteenth repair: a paragraph the Doc
    deleted above it is the Doc's delete, never in the table's conflict)."""
    out: list[dict] = []
    for g in sorted(groups, key=lambda g: (g["lo"], g["hi"])):
        if out and _meet((out[-1]["lo"], out[-1]["hi"], out[-1]["even"]), (g["lo"], g["hi"], g["even"])) and \
                not ((out[-1].get("atomic") or g.get("atomic")) and out[-1]["hi"] <= g["lo"]):
            last = out[-1]
            out[-1] = {"lo": last["lo"], "hi": max(last["hi"], g["hi"]), "hs": sorted(last["hs"] + g["hs"]),
                       "conflict": last["conflict"] or g["conflict"], "even": last["even"] and g["even"],
                       "atomic": last.get("atomic") or g.get("atomic")}
        else:
            out.append(g)
    return out


def _past(line: str, n: int) -> tuple:
    """A table row's cells past its table's `n` columns, each stripped, the empty ones at the end left out: what of
    the row no Doc holds, compared whole, any characters."""
    cells = _md_table_split(line.strip())
    cells = [x.strip() for x in (cells[1:] if cells and not cells[0].strip() else cells)[n:]]
    while cells and not cells[-1]:
        cells.pop()
    return tuple(cells)


def _hidden(a: list[str]) -> dict:
    """A text's lines that hold text no unit reads, each as (its table's columns, that text by `_past`): a table
    row's cells past its table's last column, which a Doc never holds (the twelfth repair: a Doc's delete of the row
    lost them in silence; the thirteenth: compared whole, not as words, so a `✓` is text too). A table that holds
    one is THE ATOMIC RULE's (`_atomic`, the eighteenth repair)."""
    out = {}
    for u in units("\n".join(a))[0]:
        if u["kind"][0] == "row" and u["map"][1] - u["map"][0] == 1:
            i, n = u["map"][0], sum(t[0] == "|" and "cell" in t[1] for t in u["tokens"])
            if extra := _past(a[i], n):
                out[i] = (n, extra)
    return out


def _tables(lines: list[str]) -> list[tuple[int, int]]:
    """A text's tables by its reading, each (its first line, past its last): a run of row units, each starting
    where the one before it ends."""
    out: list = []
    for u in units("\n".join(lines))[0]:
        if u["kind"][0] == "row":
            if out and out[-1][1] == u["map"][0]:
                out[-1] = (out[-1][0], u["map"][1])
            else:
                out.append(tuple(u["map"]))
    return out


def _cut_row(line: str, n: int) -> str:
    """A table row with its cells past its table's `n` columns taken out, as a Doc holds it: the row up to the pipe
    that ends its n-th cell, as `_md_table_split` reads the pipes, its line end kept."""
    end = "\r" if line.endswith("\r") else ""
    pipes = [k for k, ch in enumerate(line) if ch == "|" and not (k and line[k - 1] == "\\")]
    return line[:pipes[n - 1 + line.strip().startswith("|")] + 1] + end


def _changing(lo: int, hi: int, hunks: list, a: list[str]) -> set[int]:
    """The changes of `hunks`, one side's, each (start, end, lines) in the base `a`, that change the base's stretch
    lo to hi, a table, by their indexes: one that takes out a line of it or puts lines in inside it, and one at its
    edge that leaves a line with words against its first or last line where a blank line or the text's edge stood,
    so that the table reads otherwise (`_reads_apart`: a row added after its last, a paragraph under it read as a
    row, the table under a list item read into it). One at its edge that leaves a blank line there, a paragraph
    deleted above it, is not, nor one whose line reads apart from it, a list item under it (the nineteenth repair,
    F1: such an item made a false conflict)."""
    out = set()
    for n, (i1, i2, lines) in enumerate(hunks):
        if i1 < hi and i2 > lo or i1 == i2 and lo < i1 < hi:
            out.add(n)
        elif i1 == hi and (hi == len(a) or not a[hi].strip()):
            nxt = lines[0] if lines else a[i2] if i2 < len(a) else ""
            if nxt.strip() and not _reads_apart(a[lo:hi], nxt, True):
                out.add(n)
        elif i2 == lo and (lo == 0 or not a[lo - 1].strip()):
            prv = lines[-1] if lines else a[i1 - 1] if i1 > 0 else ""
            if prv.strip() and not _reads_apart(a[lo:hi], prv, False):
                out.add(n)
    return out


def _reads_apart(stretch: list[str], line: str, after: bool) -> bool:
    """Whether `line`, put against the last line of `stretch` (`after`) or above its first with no blank line
    between, reads as it reads alone, a unit of its own, and every unit of the stretch as it reads alone."""
    k = len(stretch) if after else 0
    alone = [(u["kind"], u["map"][0] + (not after), u["map"][1] + (not after)) for u in units("\n".join(stretch))[0]]
    both = units("\n".join(stretch + [line] if after else [line] + stretch))[0]
    own = [u["kind"] for u in units(line)[0]]
    return [u["kind"] for u in both if list(u["map"]) == [k, k + 1]] == own and \
        [(u["kind"], *u["map"]) for u in both if list(u["map"]) != [k, k + 1]] == alone


def _atomic(a: list[str], b: list[str], c: list[str], hs: list, slide: bool = True) -> list[tuple]:
    """THE ATOMIC RULE (the eighteenth repair): a table of the file's text `b` that holds a cell past its last
    column (`_hidden`) is one place, never merged inside. Each such table as the base's stretch it stands at by the
    file's own changes (sides 0 and 1 of `hs`, `_changes`), widened to every table of the base and every change of
    the file's it reaches into, so the base's table is found from the base's and the file's texts alone; with the
    changes that make it one place, the file's that put its lines in or change its stretch and the Doc's that change
    it (`_changing`, by sides 0 and 2: a change both made alike is the Doc's too), and whether there is one of the
    Doc's. As (first base line, past the last, those changes, changed), in order. A table the file put in where the
    base has none is no stretch of the base: the Doc cannot have changed it. Where the Doc left the base's tables of a
    stretch whole, its changes there are first put elsewhere where they give the same text (`_slid_off`, in place in
    `hs`, then read again with `slide` off)."""
    rows = _hidden(b)
    if not rows:
        return []
    where: list = []  # each line of b: the base stretch it stands for, and the change that put it in, or None
    q = 0
    for k, h in enumerate(hs):
        if h[0] in (0, 1):
            where += [((i, i + 1), None) for i in range(q, h[1])] + [((h[1], h[2]), k)] * len(h[3])
            q = h[2]
    where += [((i, i + 1), None) for i in range(q, len(a))]
    mine = {k for k, h in enumerate(hs) if h[0] in (0, 1)}
    reach = _tables(a) + [(hs[k][1], hs[k][2]) for k in mine]
    spans: list = []
    for u0, u1 in _tables(b):
        if not any(u0 <= i < u1 for i in rows):
            continue
        lo, hi = min(where[j][0][0] for j in range(u0, u1)), max(where[j][0][1] for j in range(u0, u1))
        while True:
            wider = [(s0, s1) for s0, s1 in reach if s0 < hi and s1 > lo]
            nlo, nhi = min([lo] + [s[0] for s in wider]), max([hi] + [s[1] for s in wider])
            if (nlo, nhi) == (lo, hi):
                break
            lo, hi = nlo, nhi
        spans.append((lo, hi, {where[j][1] for j in range(u0, u1)} - {None}))
    joined: list = []
    for lo, hi, ks in sorted(spans, key=lambda s: s[:2]):
        if joined and lo < joined[-1][1]:
            joined[-1] = (joined[-1][0], max(hi, joined[-1][1]), joined[-1][2] | ks)
        else:
            joined.append((lo, hi, ks))
    doc = [k for k, h in enumerate(hs) if h[0] in (0, 2)]
    out = []
    for lo, hi, ks in joined:
        ks = ks | {k for k in mine if hs[k][1] < hi and hs[k][2] > lo or hs[k][1] == hs[k][2] and lo < hs[k][1] < hi}
        theirs = {doc[n] for n in _changing(lo, hi, [hs[k][1:4] for k in doc], a)} if lo < hi else set()
        out.append((lo, hi, ks | theirs, theirs))
    if slide and any(_slid_off(a, c, hs, lo, hi, theirs) for lo, hi, _, theirs in out if theirs):
        hs.sort(key=lambda h: (h[1], h[2], h[0]))
        return _atomic(a, b, c, hs, False)
    return [(lo, hi, ks, bool(theirs)) for lo, hi, ks, theirs in out]


def _slid_off(a: list[str], c: list[str], hs: list, lo: int, hi: int, theirs: set) -> bool:
    """The Doc's changes `theirs` of the base's stretch lo to hi, a table of THE ATOMIC RULE (`_atomic`), each put
    at another place that gives the same text (`_slides`), wholly outside the stretch and changing it no more
    (`_changing`), where the Doc left every table of the stretch: each stands whole in the Doc's text as a table of
    its own, its cells past the last column aside (`_bare`), as many times as in the base. So a delete of another
    table with the same header, which a diff lines up across this one, is the delete of that table (the nineteenth
    repair, F2). In place in `hs`; whether all were put so, else none is."""
    bare_a, bare_c = _bare(a), _bare(c)
    whole = collections.Counter(tuple(bare_c[s:e]) for s, e in _tables(c))
    if not all(whole[t] == n for t, n in collections.Counter(
            tuple(bare_a[s:e]) for s, e in _tables(a) if lo <= s and e <= hi).items()):
        return False
    moved = {}
    for k in theirs:
        if hs[k][0] != 2 or hs[k][1] != hs[k][2] and hs[k][3]:  # a change both made, or one that replaces: stays
            return False
        for s, e, put, q in _slides(a, [hs[k][1], hs[k][2], hs[k][3], hs[k][5]], 0, len(a)):
            if not (s < hi and e > lo or s == e and lo < s < hi) and not _changing(lo, hi, [(s, e, put)], a):
                moved[k] = [2, s, e, put, None, q]
                break
        else:
            return False
    for k, h in moved.items():
        hs[k] = h
    return True


def _atomic_changed(base: str, ours: str, theirs: str) -> frozenset:
    """The tables of the file's text `ours` that hold a cell past their last column (`_atomic`) that the Doc's text
    `theirs` changes, as `merge_b` reads them, each as its stretch of the base: each is then a conflict. Empty, and
    so false, where there is none."""
    if "|" not in ours or not _hidden(b := ours.split("\n")):
        return frozenset()
    a, c = base.split("\n"), theirs.split("\n")
    return frozenset(x[:2] for x in _atomic(a, b, c, _changes(a, b, c)) if x[3])


def _bare(lines: list[str]) -> list[str]:
    """Lines with each table row's cells past its table's last column taken out (`_cut_row`), as a Doc holds them."""
    hidden = _hidden(lines)
    return [_cut_row(x, hidden[i][0]) if i in hidden else x for i, x in enumerate(lines)]


def _cells_back(a: list[str], bare: list[str], text: str, changed: set) -> str:
    """A carry's text of the base `a` read bare (`_bare`) with each table of the base that holds a cell past its
    last column put back as the base holds it, cells and all, where the Doc did not change it: neither the carry's
    text (`_changing`) nor the Doc's own texts (`changed`, the indexes of the base's tables, `_carry_b`) say so.
    A table the Doc changed stays as the Doc holds it, no such cell in it, which the merge's atomic rule then makes a
    conflict whose Doc's side it is (finding a of the eighteenth repair: a carry pairs rows by place, and wrote a
    moved row's cell onto the row that took its place). Where the carry's text changed the table's stretch but
    holds the bare table whole, as a table of its own, its delimiter row as any other, once, as the bare base does,
    it is put back there (the nineteenth repair: a table and a paragraph the Doc put above it with the same header,
    which the carry's diff read into the table, as F2's rule reads the Doc's text)."""
    x = text.split("\n")
    hunks = [(h[0], h[1], h[2]) for h in _hunks(bare, x)]
    hidden = _hidden(a)

    def whole(lines: list[str]) -> tuple:
        return tuple("|-|" if _DELIM_ROW.match(y.strip()) else y for y in lines)
    for n, (lo, hi) in enumerate(_tables(a)):
        if not any(lo <= i < hi for i in hidden) or n in changed:
            continue
        if not _changing(lo, hi, hunks, bare):
            at = lo + sum(len(h[2]) - (h[1] - h[0]) for h in hunks if h[1] <= lo)  # the table's first line in x
            x[at:at + hi - lo] = a[lo:hi]
        elif len(found := [s for s, e in _tables(x) if whole(x[s:e]) == whole(bare[lo:hi])]) == 1 and \
                [whole(bare[s:e]) for s, e in _tables(bare)].count(whole(bare[lo:hi])) == 1:
            x[found[0]:found[0] + hi - lo] = a[lo:hi]
    return "\n".join(x)


# Two repairs of rules 2 around the carry, PT-066's plan step 4.2 (rows G8, G9 and G14 of tests/test-misses.md). The
# carry itself is the simulation's (`OneCarry`) and stays as it is; each repair runs on what it gives.
_URI_TAG = re.compile(r"<[A-Za-z][A-Za-z0-9+.-]{1,31}:[^<>\s]*>|<[^<>\s@]+@[^<>\s]+>")
_TITLED = re.compile(r"\]\((\S+)[ \t]+(\"[^\"\n]*\"|'[^'\n]*')\)")
_NUMBER = re.compile(r"^([ \t>]*)(\d{1,9})(?=[.)])")
_CLOSE = re.compile(r"^([ >\t]*)(?:(?:[-*+]|\d+[.)])[ \t]+)*(`{3,}|~{3,})")
_DELIMS = re.compile(r"^[ \t>]*\|?(?:[ \t]*:?-+:?[ \t]*\|)*[ \t]*:?-+:?[ \t]*\|?[ \t]*$")  # outer pipes or none
_OPENER = re.compile(r"^[ >\t]*(?:[-*+]|\d{1,9}[.)]|#{1,6})(?:[ \t]|$)")
_ENTITY = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
_DEFINED = re.compile(r"(?m)^[ \t]{0,3}\[([^\]\n^][^\]\n]*)\]:")


def _forms_held(region: list[str], text: str) -> bool:
    """Whether the file's lines `region` hold a form only the file has that writing them from the Doc's reading would
    lose without a file-only part to show it: an entity (`&nbsp;` read as a space) or a link to a reference
    definition of the file's (written again inline, the definition left unused and its title no longer applying)."""
    body = "\n".join(region)
    if _ENTITY.search(body):
        return True
    labels = {" ".join(m.group(1).split()).lower() for m in _DEFINED.finditer(text)}
    return any(" ".join(m.group(1).split()).lower() in labels
               for m in re.finditer(r"\[([^\[\]\n]+)\](?!\()", body))


def _odd_escape(text: str, at: int) -> bool:
    """Whether the character at `at` is escaped: an odd run of backslashes right before it."""
    k = at
    while k and text[k - 1] == "\\":
        k -= 1
    return (at - k) % 2 == 1


def _code_spans(text: str) -> list:
    """Where the code spans of a unit's text stand: a run of backticks no backslash escapes, closed by the next run of
    as many."""
    runs = [m for m in re.finditer(r"`+", text) if not _odd_escape(text, m.start())]
    out, k = [], 0
    while k < len(runs):
        close = next((j for j in range(k + 1, len(runs)) if len(runs[j].group(0)) == len(runs[k].group(0))), None)
        if close is None:
            k += 1
            continue
        out.append((runs[k].start(), runs[close].end()))
        k = close + 1
    return out


def _note_marks(text: str) -> list:
    """Each footnote mark of a unit's text outside a code span, in order: (where it starts, where it ends, whether it
    is escaped, `\\[^1\\]`, its label). A mark is escaped by an odd run of backslashes before its `[`."""
    spans, out = _code_spans(text), []
    for m in re.finditer(r"\[\^([^\[\]\n]*?)(\\?)\]", text):  # a label holds no bracket
        escaped = _odd_escape(text, m.start())
        if any(a <= m.start() < b for a, b in spans) or not m.group(1) or bool(m.group(2)) != escaped:
            continue
        out.append((m.start() - escaped, m.end(), escaped, m.group(1)))
    return out


def _notes_kept(base: str, carried: str, theirs: str) -> str:
    """The carried text with each footnote mark of a unit the carry wrote escaped or bare as the Doc's export has it:
    the export writes a footnote's mark bare, `[^1]`, and the same characters typed as text escaped, `\\[^1\\]`,
    while the carry, writing a unit whole from its reading, escapes every one, and the footnote would lose its mark.
    Each unit the carry wrote is paired with the export's unit it was written from, and their marks outside code
    spans one for one in order, the file's own label kept; where the two hold another number of marks, the unit
    stays as the carry wrote it. Only where the reading stays as it was."""
    if "[^" not in carried:
        return carried
    C, lines = units(carried)
    N = units(theirs)[0]
    kept = {tuple(u["src"]) for u in units(base)[0]}
    out = list(lines)
    for n, c in pair(C, N)[0].items():
        if tuple(C[c]["src"]) in kept:
            continue
        ct = "\n".join(C[c]["src"])
        mine, doc = _note_marks(ct), _note_marks("\n".join(N[n]["src"]))
        if not mine or len(mine) != len(doc):
            continue
        new = ct
        for (a, b, escaped, label), (_, _, want, _) in reversed(list(zip(mine, doc))):
            if escaped != want:
                new = new[:a] + ("\\[^%s\\]" % label if want else "[^%s]" % label) + new[b:]
        if new != ct:
            k = C[c]["map"][0]
            out[k:k + len(C[c]["src"])] = new.split("\n")
    if out == lines:
        return carried
    text = "\n".join(out)
    if [u["key"] for u in units(text)[0]] != [u["key"] for u in C]:
        return carried
    return restore(carried, text)


def _md_only(text: str, us, lines) -> collections.Counter:
    """`file_only`, but an autolink or a link's address in angle brackets is no tag: the reading holds its address,
    so the address written another way loses nothing."""
    return collections.Counter(p[:2] for p in file_only(text, us, lines)
                               if not (p[0] == "tag" and (_URI_TAG.fullmatch(p[1]) or "](" + p[1] in text)))


def _trail(u) -> int:
    """How many empty lines end a code unit's tokens."""
    k = 0
    while k < len(u["tokens"]) and u["tokens"][len(u["tokens"]) - 1 - k][0] == "":
        k += 1
    return k


def _untrailed(u, k: int):
    """A code unit with `k` of its ending empty lines taken off; ValueError where it has fewer."""
    if k > _trail(u):
        raise ValueError
    return dict(u, tokens=u["tokens"][:len(u["tokens"]) - k])


def _code_lines_of(u) -> list:
    """A code unit's lines without the empty lines that end it."""
    return texts(_untrailed(u, _trail(u))["tokens"])


def _alike(f, s, deleted: bool) -> bool:
    """The file's unit holds nothing its Doc's unit does not, by the reading: the same kind and tokens, a code block's
    ending empty lines aside, which the Doc holds as an empty paragraph, and its info string, unless the Doc deleted
    the unit, which takes the info string with it."""
    if f["kind"] != s["kind"]:
        return False
    if f["kind"][0] == "code":
        return _code_lines_of(f) == _code_lines_of(s) and \
            (deleted or (f.get("info") or "") == (s.get("info") or ""))
    return f["tokens"] == s["tokens"]


def _code_framed(f, s, n):
    """`change_code` on a code block whose tokens end in more empty lines than the file's body shows (a fence left
    open before an empty line, CB-397) or than the file holds (an empty block the Doc holds as an empty paragraph,
    CB-016): the empty lines are taken off all three first. None where they cannot be."""
    try:
        e = len(f["tokens"]) - len(code_parts(f)[1])
        if e < 0:
            return None
        f, s, n = _untrailed(f, e), _untrailed(s, e), _untrailed(n, e)
        d = _trail(s) - _trail(f)
        if d < 0:
            return None
        s, n = _untrailed(s, d), _untrailed(n, min(d, _trail(n)))
        return change_code(f, s, n)
    except (ValueError, Conflict):
        return None


def _by_reading(file_text: str, last: str, new: str, stop: Conflict) -> str | None:
    """The file with each stretch the carry stopped written from the Doc's reading, as `pull --force` writes it, where
    that loses nothing only the file holds; None where any stretch cannot be, so the conflict stays. A stretch is
    written so where each of the file's units in it reads as the Doc's unit it is paired with (`_alike`) and no
    file-only part of its lines is lost, but with units the Doc deleted whole, whose words are gone from it, where
    no stopped stretch adds a unit (CB-023): a join, a heading made text, a link's words changed, a column inserted
    (G8, G9). A code block changed in place keeps the file's fence and frame (`_code_framed`); two units the Doc
    joined that stand apart in the file are joined in the file's own lines where every unit between them is one the
    Doc holds elsewhere (a footnote's text, FN-001); units added after a fence left open close it first (CB-027). The
    file then read again must be, unit for unit, what the Doc's change asks for, else None. A rule of the design's
    (`design`) is never undone so."""
    if not stop.stops or any(x[5] for x in stop.stops):
        return None
    stopped = {x[0] for x in stop.stops}
    for mode in MODES:
        steps = carry(file_text, last, new, mode, set())[1][7][6]
        (text, want), state = carry(file_text, last, new, mode, set(range(len(steps))) - stopped)
        if {x[0] for x in state[6]} == stopped and check(file_text, text, want, state) is None:
            break
    else:
        return None
    F = state[0]
    S, N, pairs, origin, of, spans, steps = state[7]
    P, lines = units(text)
    at = {fi: k for k, fi in enumerate(origin) if fi is not None}
    was = {j: i for step, i, j in steps if step == "change" and i in pairs}
    paired = set(pairs.values())
    edits = {}  # P's first unit -> (P's last unit + 1, lines, the units it must read as, whether only a delete)
    closes = set()  # P's units, a fence left open that units added after it close

    def doc_lines(j1, j2, region):
        """The Doc's units as the file's lines; None where Google's export holds a line that opens a block, bare,
        inside a unit the reader reads as text (a nested item, LI-013 D05): which block the Doc holds is not sure."""
        out = []
        for j in range(j1, j2):
            if N[j]["kind"][0] in ("para", "heading", "item") and any(_OPENER.match(x) for x in N[j]["src"][1:]):
                return None
            if out and N[j]["map"][0] > N[j - 1]["map"][1]:
                out.append("")
            f = F[pairs[was[j]]] if j in was else None
            out += doc_side(f, S[was[j]] if j in was else None, N[j])
        titles = {m.group(1): m.group(2) for x in region for m in _TITLED.finditer(x)}
        out = [re.sub(r"\]\((\S+?)\)", lambda m: "](%s %s)" % (m.group(1), titles[m.group(1)])
                      if m.group(1) in titles else m.group(0), x) for x in out]
        delims = [x for x in region if "|" in x and _DELIMS.match(x)]
        cells = [c.strip() for x in delims for c in x.strip(" \t>").strip("|").split("|")]
        if delims and (len(delims) != 1 or len({(c.startswith(":"), c.endswith(":")) for c in cells}) != 1):
            return None  # the file's columns aligned each its own way, which the Doc does not hold: which is whose
        if delims:  # a table's delimiter row in the file's own form, its first cell's for every column
            out = [re.sub(r":?-+:?", cells[0], x) if _DELIM_ROW.match(x.strip()) else x for x in out]
        return out

    def put(k0, edit) -> bool:
        if k0 in edits:
            return False
        edits[k0] = edit
        return True

    inv = {f: i for i, f in pairs.items()}
    for g in sorted({of[k] for k in stopped}):
        i1, i2, j1, j2 = spans[g]
        inside = [step for k, step in enumerate(steps) if of[k] == g]
        if any(i not in pairs for i in range(i1, i2)):
            return None
        fis = [pairs[i] for i in range(i1, i2)]
        if any(fi not in at for fi in fis):
            return None
        if len(inside) == 1 and inside[0][0] == "join" and len(fis) == 2 and fis[1] > fis[0] + 1:
            _, i, j = inside[0]
            if any(k not in at or k not in inv or i1 <= inv[k] < i2 for k in range(fis[0] + 1, fis[1])):
                return None
            try:
                joined, w = join_units(F[fis[0]], F[fis[1]], S[i], S[i + 1], N[j])
            except Conflict:
                return None
            if not (put(at[fis[0]], (at[fis[0]] + 1, joined, [w], False)) and
                    put(at[fis[1]], (at[fis[1]] + 1, [], [], False))):
                return None
            continue
        if fis and fis != list(range(fis[0], fis[-1] + 1)):
            return None
        if len(inside) == 1 and inside[0][0] == "change" and {F[fis[0]]["kind"][0], S[i1]["kind"][0],
                                                          N[j1]["kind"][0]} == {"code"}:
            framed = _code_framed(F[fis[0]], S[i1], N[j1])
            if framed is not None:
                if not put(at[fis[0]], (at[fis[0]] + 1, framed[0], [dict(framed[1], kind=F[fis[0]]["kind"])],
                                        False)):
                    return None
                continue
        if not all(_alike(F[fi], S[i], j1 == j2) for fi, i in zip(fis, range(i1, i2))):
            return None
        if fis:
            k0, k1 = at[fis[0]], at[fis[-1]] + 1
            region = lines[P[k0]["map"][0]:P[k1 - 1]["map"][1]]
            if j1 < j2 and _forms_held(region, text):
                return None
            lines_of = doc_lines(j1, j2, region)
            if lines_of is None or not put(k0, (k1, lines_of, N[j1:j2], j1 == j2)):
                return None
            continue
        anchor = next((pairs[k] for k in range(i1 - 1, -1, -1) if k in pairs), None)
        if anchor is None or anchor not in at or (anchor + 1 < len(F) and anchor + 1 not in paired):
            return None
        k = at[anchor] + 1
        if P[k - 1]["kind"][0] == "code" and P[k - 1].get("fenced") and not code_parts(P[k - 1])[2]:
            closes.add(k - 1)
        lines_of = doc_lines(j1, j2, [])
        if lines_of is None or not put(k, (k, lines_of, N[j1:j2], False)):
            return None

    out = list(lines)
    for k0 in sorted(edits, reverse=True):
        k1, new_lines, ws, _ = edits[k0]
        a = P[k0]["map"][0] if k0 < k1 else P[k0 - 1]["map"][1]
        b = P[k1 - 1]["map"][1] if k0 < k1 else a
        before = next((u["kind"] for u in P[:k0] if u["map"][1] == a), None)
        after = P[k1]["kind"] if k1 < len(P) and P[k1]["map"][0] == b else None
        fence = []
        if k0 == k1 and k0 - 1 in closes:  # the fence left open is closed right after its last line
            m = _CLOSE.match(P[k0 - 1]["src"][0])
            fence, before = [re.sub(r"\S", " ", m.group(0)[:m.start(2)]) + m.group(2)], None
        new_lines = list(new_lines)
        if new_lines:
            if (fence or a and out[a - 1].strip()) and not _tight(before, ws[0]["kind"] if ws else None):
                new_lines = [""] + new_lines
            if b < len(out) and out[b].strip() and not _tight(ws[-1]["kind"] if ws else None, after):
                new_lines.append("")
        elif a and b < len(out) and out[a - 1].strip() and out[b].strip() and not _tight(before, after):
            new_lines = [""]  # the Doc's empty line between the blocks a deleted one stood between (CB-023)
        elif (not a or out[a - 1] == "") and b < len(out) and out[b] == "":
            b += 1  # a deleted block takes one of its two empty lines with it
        out[a:b] = fence + new_lines
    expected = []
    for k, u in enumerate(P + [None]):
        if k in edits:
            expected += [("new", w) for w in edits[k][2]]
        if u is not None and not any(k0 <= k < edits[k0][0] for k0 in edits):
            expected.append(("closed" if k in closes else "same", u))
    result = "\n".join(out)
    R, rlines = units(result)
    if len(R) != len(expected):
        return None
    for r, (how, w) in zip(R, expected):
        if how == "same" and (r["src"] != w["src"] or r["kind"] != w["kind"]):
            return None
        if how == "closed" and not (r["kind"] == w["kind"] and r.get("info") == w.get("info") and
                                    _code_lines_of(r) == _code_lines_of(w)):
            return None
        if how == "new":
            if r["kind"] != w["kind"]:
                return None
            if w["kind"][0] == "code":
                if _code_lines_of(r) != _code_lines_of(w) or \
                        (r.get("info") or "") != (w.get("info") or ""):
                    return None
            elif [t[:2] for t in r["tokens"]] != [t[:2] for t in w["tokens"]]:
                return None
    had, doc_chars = _md_only(text, P, lines), chars(N)
    added = any(e[2] for e in edits.values())  # a delete beside units added may be half a move: nothing goes
    for k0, (k1, _, _, deleted) in edits.items():
        for u in P[k0:k1] if deleted and not added else ():
            if not (chars([u]) and chars([u]) in doc_chars):  # its words gone from the Doc, not moved: as `check`
                had -= _md_only("\n".join(u["src"]), units("\n".join(u["src"]))[0], u["src"])
    if had - _md_only(result, R, rlines):
        return None
    return restore(file_text, result)


def _renumbered(base: str, last: str, new: str, carried: str) -> str:
    """The carried file with each numbered item's number the Doc's, where the file's number was the Doc's before the
    change: Google numbers a list again after an item is deleted or taken out of it, and the carry keeps the file's
    lines (G14). A list the file numbers its own way, `1.` on every item, keeps it. Where the numbers change the
    reading in any other way, the carried file as it was."""
    F, S, N = units(base)[0], units(last)[0], units(new)[0]
    C, lines = units(carried)

    def num(u):
        m = _NUMBER.match(u["src"][0]) if u["kind"][:2] == ("item", "ordered") else None
        return int(m.group(2)) if m else None

    agree = {f for s, f in pair(F, S)[0].items() if num(F[f]) is not None and num(F[f]) == num(S[s])}
    origin = pair(F, C)[0]
    out = list(lines)
    for n, c in pair(C, N)[0].items():
        if origin.get(c) in agree and num(C[c]) is not None and num(N[n]) is not None and num(C[c]) != num(N[n]):
            k = C[c]["map"][0]
            out[k] = _NUMBER.sub(lambda m: m.group(1) + str(num(N[n])), out[k], count=1)
    if out == lines:
        return carried
    text = "\n".join(out)
    if [(u["kind"], u["tokens"]) for u in units(text)[0]] != [(u["kind"], u["tokens"]) for u in C]:
        return carried
    return restore(carried, text)


# The literal form of a block (PD-005 R6, the row "A new code block, rule or quote"; PT-066 plan step 7): a new code
# block, rule or quote the file puts right after a plain paragraph is written as its source lines, each a paragraph of
# plain text, by one insert of a newline and the lines at the end of that paragraph (`_new_literal`). Google's export
# then joins the paragraph and the lines by hard breaks and escapes the marks (pilot 9; the live run's W6, both runs):
# `Para.  \n\`\`\`python  \nqq \= 1  \n\`\`\``. Measured only so: after one newline, behind a plain paragraph, each
# line holding words and no blank line, no white space at its start or end (W6 names those). Inside a line put in as
# a paragraph of its own, pilot 9 and pilot 11 measured only these marks, each given back behind a backslash or as it
# stands: `` ` = _ - > # * + . [ ] ``, with ASCII letters, digits and single spaces; so a literal holds no other
# character (`LITERAL_CHARS`), and a rule is `---` alone, the one pilot 9 and W6 measured.
LITERAL_CHARS = frozenset(string.ascii_letters + string.digits + " " + "`=_->#*+.[]")
# The marks of a style or a link in an export's line: Google writes each of them behind a backslash where it is text
# (pilot 11: `QQ \*a\* \_b\_ \[x\] \`c\` QQ`), so one standing bare in a literal's line is a person's bold, italic,
# code font, strikethrough or link on its words, which the md's block cannot hold
STYLE_MARKS = re.compile(r"(?<!\\)(?:\\\\)*[*_`\[\]~<]")


def literal_lines(u: dict) -> list[str] | None:
    """The lines the literal form of a unit writes, each a paragraph of plain text: its source lines as the file has
    them; None for a unit no literal form is measured for. A fenced code block at the margin, fenced by backticks and
    closed; a rule written `---`; a quote's paragraph, one level deep, each line behind its `>`."""
    kind, src = u["kind"], list(u.get("src") or [])
    if kind[0] == "code":
        if kind[3:] != (0, 0) or not u.get("fenced") or not src[:1] or not src[0].startswith("```") or \
                not code_parts(u)[2]:
            return None
    elif kind[0] == "rule":
        if kind[3:] != (0, 0) or src != ["---"]:
            return None
    elif kind != ("para", "", "", 1, 0) or not all(x.startswith(">") for x in src):
        return None
    if not src or any(not x or x != x.strip() or "  " in x or not LITERAL_CHARS.issuperset(x) for x in src):
        return None
    return src


def _unescaped(line: str) -> str:
    return re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", line)


def _as_literal(u: dict) -> tuple[dict, dict] | None:
    """An export's unit read as a plain paragraph followed by one block in its literal form, or None: its first line,
    hard broken, the paragraph; the lines after it, their escapes taken off, the block, read as markdown, whose
    literal form they must be (`literal_lines`). Never where a style or a link stands on the lines' words, in the
    export's reading or as a mark left bare (`STYLE_MARKS`): those are a person's, which a code block, a rule or the
    md's quote does not hold, so the unit stays the paragraph the export shows and the carry writes it as text or
    stops."""
    src = u.get("src") or []
    if u["kind"] != ("para", "", "", 0, 0) or len(src) < 2 or not all(x.endswith("  ") for x in src[:-1]):
        return None
    tokens = u["tokens"]
    lines_at = next((k for k, t in enumerate(tokens) if t[0] == BREAK), len(tokens))
    if any(t[1] or t[2] for t in tokens[lines_at:]) or any(STYLE_MARKS.search(x) for x in src[1:]):
        return None
    lines = [_unescaped(x[:-2] if x.endswith("  ") else x) for x in src[1:]]
    head, block = units(src[0][:-2] + "\n")[0], units("\n".join(lines) + "\n")[0]
    if len(head) != 1 or head[0]["kind"] != ("para", "", "", 0, 0) or len(block) != 1 or \
            literal_lines(block[0]) != lines:
        return None
    at = u["map"][0]
    head[0]["map"], block[0]["map"] = [at, at + 1], [at + 1, u["map"][1]]
    return head[0], block[0]


def _literal_at(R: list[dict], E: list[dict]) -> dict:
    """Which of an export's units `E` are the tool's literal form of a block that `R`, the file's units, holds right
    after a plain paragraph: {index in E: (the paragraph, the block)}. Nothing in the Doc tells the tool's literal
    from a person's own text, so the Doc is not read alone, as for a tick (`resolve`): it is the tool's only where the
    file holds that paragraph and that block side by side, reading as the export's two do, the block's lines its
    literal form, matched in order, each of the file's pairs once, and holds no unit with the export's text itself."""
    want = [(reading(R[i]), literal_lines(R[i + 1]), reading(R[i + 1]), R[i + 1].get("info"))
            for i in range(len(R) - 1) if R[i]["kind"] == ("para", "", "", 0, 0) and literal_lines(R[i + 1])]
    if not want:
        return {}
    plain, out, at = {loose(u) for u in R}, {}, 0
    for e, u in enumerate(E):
        two = _as_literal(u) if loose(u) not in plain else None
        if two is None:
            continue
        got = (reading(two[0]), two[1]["src"], reading(two[1]), two[1].get("info"))
        k = next((n for n in range(at, len(want)) if want[n] == got), None)
        if k is not None:
            out[e], at = two, k + 1
    return out


def read_literals(R: list[dict], E: list[dict]) -> list[dict]:
    """An export's units with the tool's literal form of a block read as the paragraph and the block the file
    holds (`_literal_at`), each marked `literal`: `joined` the paragraph, `block` the block."""
    lit = _literal_at(R, E)
    out = []
    for e, u in enumerate(E):
        out += [dict(lit[e][0], literal="joined"), dict(lit[e][1], literal="block")] if e in lit else [u]
    return out


def as_blocks(export: str, file_text: str) -> str:
    """An export's text with the tool's literal form of each block written as the file holds it, the paragraph,
    an empty line and the block (`_literal_at`): what the export reads as, to md2gdoc."""
    E, lines = units(export)
    return _as_written(E, lines, _literal_at(units(file_text)[0], E))


def literal_texts(file_text: str, last: str, new: str) -> tuple[str, str]:
    """The last export `last` and the new one `new` with the tool's literal form of a block written as the file holds
    it, for the carry (`_carry_read`): in `last` where the file holds the paragraph and the block (`_literal_at`); in
    `new` the unit the literal became, where it is the same or changed, read so where it still reads as a paragraph
    and one block of the same kind, its fence closed: so a person's edit of the literal's words is a change of the
    block's, and any other is a change of the paragraph the export shows, which the carry writes as words or stops.
    Done on the texts, so the carry itself stays the simulation's (tests/roundtrip/design/carry.py)."""
    (S, sl), (N, nl) = units(last), units(new)
    lit = _literal_at(units(file_text)[0], S)
    if not lit:
        return last, new
    to = {}
    for tag, i1, i2, j1, j2 in matcher([u["key"] for u in S], [u["key"] for u in N]).get_opcodes():
        if tag == "equal":
            to.update({i1 + k: j1 + k for k in range(i2 - i1)})
    to.update({i: j for step, i, j in align(S, N) if step == "change"})
    split = {}
    for i, (_, x) in lit.items():
        two = _as_literal(N[to[i]]) if i in to else None
        if two is not None and two[1]["kind"] == x["kind"]:
            split[to[i]] = two
    return _as_written(S, sl, lit), _as_written(N, nl, split)


def _as_written(E: list[dict], lines: list[str], lit: dict) -> str:
    """An export's lines with each literal of `lit` written as the paragraph, an empty line and the block."""
    lines = list(lines)
    for e in sorted(lit, reverse=True):
        a, b = E[e]["map"]
        lines[a:b] = [lines[a][:-2], ""] + lit[e][1]["src"]
    return "\n".join(lines)


def _carry_read(base: str, snapshot: str, theirs: str, alone: bool = False) -> str:
    """`carry_checked`'s text, its footnote marks bare or escaped as the Doc's export has them (`_notes_kept`). With
    `alone`, the file unchanged since the last sync so only the Doc changed, a stopped stretch is written from the
    Doc's reading where nothing is lost so (`_by_reading`), and a numbered list numbered as the Doc numbers it
    (`_renumbered`); where the file changed too, the stop stays the conflict it was, which the merge then holds to
    the file's change (S1, S2), and the numbers stay the file's, so a renumbered line never meets the file's own
    edit of it. The Conflict otherwise. A block in the tool's literal form is read as the file's (`literal_texts`)."""
    snapshot, theirs = literal_texts(base, snapshot, theirs)
    try:
        text = carry_checked(base, snapshot, theirs)[0]
    except Conflict as c:
        text = _by_reading(base, snapshot, theirs, c) if alone else None
        if text is None:
            raise
    text = _notes_kept(base, text, theirs)
    return _renumbered(base, snapshot, theirs, text) if alone else text


def _carry_b(base: str, snapshot: str, theirs: str, alone: bool = False) -> str:
    """`carry_checked` for rules 2: the Doc's change carried into the base read bare, no cell past a table's last
    column in it (`_bare`), so the carry never hands such a cell to another row; then each table the Doc left as it
    was put back whole (`_cells_back`). Whether the Doc changed a table is read from the Doc's own two texts too: the
    snapshot's table is left where the export holds it whole, as a table of its own, its delimiter row as any other,
    as many times as the snapshot does (the nineteenth repair, as F2's rule reads the Doc's text: a table and a
    paragraph the Doc put above it with one header, the old table whole under it, changed it no more than F1's
    paragraph), the base's n-th table the snapshot's n-th, every table changed where the two hold another number of
    them: the carry may write a change of the Doc's otherwise (a table the Doc joined to the one above, whose rows the
    carry stops apart from it). A stop's `partial` and `marked` are
    put back so too, the marked text's own lines by the stop's blocks (`_stop_blocks`) or, where those are not found,
    by a diff. The carry is `_carry_read`'s, `alone` saying the file did not change since the last sync; with such a
    cell, `alone` holds only where the Doc changed no table that holds one or shares its header with one, since which
    of two tables with one header the Doc changed is not sure (F2 of the eighteenth repair's confirmation)."""
    a = base.split("\n")
    if "|" not in base or not _hidden(a):
        return _carry_read(base, snapshot, theirs, alone)
    bare, s, x = _bare(a), snapshot.split("\n"), theirs.split("\n")
    tables, shown = _tables(a), _tables(s)
    def whole(lines: list[str]) -> tuple:
        return tuple("|-|" if _DELIM_ROW.match(y.strip()) else y for y in lines)
    now, was = (collections.Counter(whole(t[lo:hi]) for lo, hi in _tables(t)) for t in (x, s))
    changed = {n for n, (lo, hi) in enumerate(shown) if now[whole(s[lo:hi])] != was[whole(s[lo:hi])]} \
        if len(tables) == len(shown) else set(range(len(tables)))
    heads = {a[lo].strip() for lo, hi in tables if any(lo <= i < hi for i in _hidden(a))}
    alone = alone and not any(a[tables[n][0]].strip() in heads for n in changed)
    try:
        return _cells_back(a, bare, _carry_read("\n".join(bare), snapshot, theirs, alone), changed)
    except Conflict as c:
        if c.partial is not None:
            p, m = c.partial.split("\n"), c.marked.split("\n")
            back = _cells_back(a, bare, c.partial, changed).split("\n")
            out = list(back)
            blocks = _stop_blocks(p, m)
            if blocks is not None:
                for q1, q2, head, tail in reversed(blocks):
                    out[q1:q2] = head + out[q1:q2] + tail
            else:
                out = list(m)
                for tag, i1, i2, j1, j2 in matcher(p, m).get_opcodes():
                    if tag == "equal":
                        out[j1:j2] = back[i1:i2]
            c.partial, c.marked = "\n".join(back), "\n".join(out)
        raise


def merge_b(base: str, ours: str, theirs: str, answer: str | None = None) -> tuple[str, int]:
    """The merge of rules 2 (PT-066 step 3, release B part 2a, the eighth repair), by changes in the base's lines:
    the file's changes and the Doc's against the base (`_changes`); changes of the two sides that touch in the base
    (`_meet`) are one place, a conflict whose sides are each side's own lines of that stretch, unless both read the
    same but for blank lines between units, where the file's are kept, or both put lines in there and the units
    each added are kept apart (`_both_added`); every other change is made whole. So, by construction:

    I1, exit 0: the text is the base with every change of each side made, but for blank lines put between two
    units the changes left with none (`_both_added`, `_parted`). I2, a conflict: each conflict answered by the file
    gives the file's text with some of the Doc's changes made, none touching one of the file's, and the same with
    the sides exchanged. I4: a side unchanged gives the other's text byte for byte, but for THE ATOMIC RULE (the
    eighteenth repair, `_atomic`): a table of the file's that holds a cell past its last column, which no Doc holds,
    is one place; the Doc left it as the base has it, it is the file's, byte for byte; the Doc changed it in any way,
    it is one conflict whose file's side is the file's whole table and whose Doc's side is what the Doc holds there,
    the file changed or not, never a merge inside it. On top, rules that make more of the text a
    conflict, each side still its own lines there: a change of one side that puts in a line with words the other
    side deleted, or put in at another place, is a unit both moved, or one moved and one deleted (I3: no line
    twice); a move (`_moves`) is a line taken out at one place and put in at another, the same line or one `_near`
    it, so a unit moved and edited on the way is one (the ninth repair), but nearness makes no conflict of a line
    one side alone changed (the tenth repair): a move, edited or not (the twelfth repair), of a line the other side
    deleted too, and a line both sides moved, edited or not, to two places or as two lines, is a conflict at its
    place, and two moves of the two sides put in at one place as two lines are one; two moves of lines the base and
    both sides hold as they are that cross are one conflict (`_crossed`); a move half in a conflict is whole in one
    (`_halved`), which is all a line deleted and one near it put in elsewhere does; a conflict whose side starts or
    ends inside a unit of its text takes that unit in (`_untorn`); and a unit of either side's view that is no unit
    of the three texts
    at the level of `held`, nor the merge of changes of both sides inside one unit of the base, or a line with words
    more often than either side holds it, makes the changes that made it one conflict (`_wrong_units`, `_widened`).
    Last, I5: a conflict's markers must read back as written (`_badly_marked`), else `Unmarkable`. `answer`, one of
    the labels, writes that side of each conflict in place of the markers. Rules 1 merges by `merge3` as it did."""
    if ours == theirs:
        return theirs, 0
    if theirs == base:
        return ours, 0
    a, b, c = base.split("\n"), ours.split("\n"), theirs.split("\n")
    if ours == base and ("|" not in ours or not _hidden(b)):
        return theirs, 0
    hs = _changes(a, b, c)
    atomic = _atomic(a, b, c, hs) if "|" in ours else []
    if ours == base and not any(x[3] for x in atomic):
        return theirs, 0
    def words(lines) -> set:
        return {x for x in lines if x.strip()}
    gone = {1: words(a) - set(b), 2: words(a) - set(c)}
    put_in: dict = {1: collections.Counter(), 2: collections.Counter()}
    # each line a side puts in by one line for one (`_even`): the base line it takes the place of, by change
    edits: dict = {1: collections.defaultdict(set), 2: collections.defaultdict(set)}
    for k, h in enumerate(hs):
        if h[0]:
            put_in[h[0]].update(words(h[3]) - words(a[h[1]:h[2]]))
            for x in words(h[3]) - words(a[h[1]:h[2]]):
                edits[h[0]][x].add((k, a[h[1]] if _even(h[1:4]) else None))
    groups = _closed([{"lo": h[1], "hi": h[2], "hs": [k], "conflict": False, "even": _even(h[1:4])}
                      for k, h in enumerate(hs)])
    for lo, hi, ks, changed in atomic:  # a table the atomic rule holds: one place, all of it, the file's whole
        # table where the Doc left it, a conflict where the Doc changed it
        if not ks:
            continue
        # its changes only: lines the Doc put in at its edge that leave the table reading as it did, which
        # `_changing` does not count, are no change of it and stay their own place, before or after it, even where
        # they met lines the file put in there (the nineteenth repair, F1: a paragraph the Doc put above it, a list
        # item under it, made a false conflict; the clause that took in every group inside its stretch took those
        # in, and nothing else, F6); every other change its groups hold is in its place, as before
        gs = [n for n, g in enumerate(groups) if ks & set(g["hs"])]
        held = [groups[n] for n in gs if groups[n].get("atomic")]  # a table of the rule already one place, whole
        ks = ks.union(*(g["hs"] for g in held))
        rest = [k for n in gs for k in groups[n]["hs"] if k not in ks and hs[k][1] == hs[k][2] in (lo, hi)]
        ks = ks.union(*(groups[n]["hs"] for n in gs)) - set(rest)
        groups = _closed([g for n, g in enumerate(groups) if n not in gs] + [{
            "lo": min([lo] + [hs[k][1] for k in ks] + [g["lo"] for g in held]),
            "hi": max([hi] + [hs[k][2] for k in ks] + [g["hi"] for g in held]), "hs": sorted(ks),
            "conflict": changed or any(g["conflict"] for g in held), "even": False, "atomic": True}] + [
            {"lo": hs[k][1], "hi": hs[k][2], "hs": [k], "conflict": False, "even": _even(hs[k][1:4])} for k in rest])

    def copies(x: str, s: int, ks: set) -> bool:
        """Whether side s's x, put in by the changes ks, and the other side's x put in elsewhere are each one line
        for one of copies of one base line, alike edits of different copies (the twelfth repair: each side ticks
        another of two equal to-do items), so no move: counted by base place, not by text."""
        mine = {old for k, old in edits[s][x] if k in ks}
        theirs = {old for k, old in edits[3 - s][x] if k not in ks}
        return None not in mine | theirs and theirs <= mine
    moves = _moves(a, hs)
    moved = {m[3] for ms in moves.values() for m in ms}  # the lines a side put in as a move, edited or not

    def apart(x: str, s: int, g: dict) -> bool:
        """Whether the other side's x is put in only at places apart from the group g, a base line with words
        between, and is neither side's move: the same line put in by each side at its own place, two additions,
        both kept (the thirteenth repair, P1: likeness never makes a conflict)."""
        if x in moved:
            return False
        for h in (h for k, h in enumerate(hs) if h[0] == 3 - s and k not in g["hs"] and
                  x in set(h[3]) - set(a[h[1]:h[2]])):
            gap = a[g["hi"]:h[1]] if h[1] >= g["hi"] else a[h[2]:g["lo"]]
            if not any(y.strip() for y in gap):
                return False
        return True
    for g in groups:  # a line with words one side puts in that the other deleted or put in elsewhere: a move
        here = {s: collections.Counter() for s in (1, 2)}
        for k in g["hs"]:
            if hs[k][0]:
                here[hs[k][0]].update(words(hs[k][3]) - words(a[hs[k][1]:hs[k][2]]))
        for s in (1, 2):
            g["conflict"] |= any(x in gone[3 - s] or put_in[3 - s][x] > here[3 - s][x] and
                                 not copies(x, s, set(g["hs"])) and not apart(x, s, g) for x in here[s])
    # nearness makes no conflict of a line only one side changed (the tenth repair): a line deleted and one `_near`
    # it put in elsewhere is a delete and an add; `_near` says what each side made of a line both changed, and
    # `_halved` joins a move's other half to a conflict there already
    at = {k: n for n, g in enumerate(groups) for k in g["hs"]}
    for s in (1, 2):
        for _, _, _, y, out, into, place in moves[s]:
            same = y == a[place]
            # a line one side moved, edited or not, that the other deleted too (the twelfth repair: a delete against
            # a change, in silence, is a fault), or that both moved, and the other put in nowhere as the same line
            # in the same group: the move against the delete, or two moves to two places or as two lines
            if hs[out][0] == 0 and not any(m[4] == out and at[m[5]] == at[into] and m[3] == y
                                           for m in moves[3 - s]):
                groups[at[into]]["conflict"] = True
            # a line one side moved, the same, that the other put in at the same place and kept where it was: a
            # copy against a move, a conflict where it was
            if same and hs[into][0] == 0 and not any(h[0] == 3 - s and h[1] <= place < h[2] for h in hs):
                groups[at[out]]["conflict"] = True
    # moves of the two sides put in at one place as two lines: no order of the two is either side's, a conflict
    # (changes that touch, so a move edited on the way counts)
    put = {s: {(at[m[5]], m[3]) for m in moves[s] if hs[m[5]][0] == s} for s in (1, 2)}
    for n in {n for n, y in put[1] for m, z in put[2] if m == n and y != z}:
        groups[n]["conflict"] = True
    held = {1: set(c), 2: set(b)}  # a cross is of lines the base and both sides hold as they are (P3)
    groups = _crossed(groups, {s: [m for m in moves[s] if m[3] == a[m[6]] and m[3] in held[s]] for s in (1, 2)})
    code = {1: _fenced_lines(b), 2: _fenced_lines(c)}
    known = [_unit_keys("\n".join(t)) for t in (a, b, c)]
    keys = {k for t in known for k in t[1]}
    spans = {n: [(*u["map"], u["kind"][0]) for u in t[0]] for n, t in enumerate(known)}
    for n in (1, 2):  # a table's rows read alone are no rows: one span
        rows: list = []
        for s0, e0, kind in spans[n]:
            if kind == "row" and rows and rows[-1][2] == "row" and rows[-1][1] == s0:
                rows[-1] = (rows[-1][0], e0, kind)
            else:
                rows.append((s0, e0, kind))
        spans[n] = [(s0, e0) for s0, e0, _ in rows]
    tried: dict = {}
    inside = ({p for s0, e0, _ in spans[0] for p in range(s0 + 1, e0)},  # places between two lines of a unit
              {e0 for _, e0, _ in spans[0]})  # and right after one
    turns = len(groups) + 2
    for turn in range(turns + 1):
        done = _assembled(a, b, c, hs, groups, code, tried, inside)
        if turn < turns and (wider := _untorn(groups, done, spans) or _halved(groups, moves) or
                             _crossed_wider(groups, moves)):
            groups = wider
            continue
        bad = [] if turn == turns else _wrong_units(done, groups, hs, keys, spans[0], b, c, a)
        if not bad:
            break
        groups = _widened(groups, hs, bad) if turn < turns - 1 else \
            [{"lo": groups[0]["lo"], "hi": groups[-1]["hi"], "hs": sorted(k for g in groups for k in g["hs"]),
              "conflict": True, "even": False}]
    views, segments, conflicts = done["views"], done["segments"], done["conflicts"]
    if not conflicts:
        return "\n".join(_parted(views[1], done["ends"], (a, b, c))), 0
    out = []
    for seg in segments:
        if len(seg) == 1:
            out += seg[0]
        elif answer:
            out += seg[0] if answer == OURS else seg[1]
        else:
            out += [f"<<<<<<< {OURS}", *seg[0], "=======", *seg[1], f">>>>>>> {THEIRS}"]
    text = "\n".join(out)
    if not answer and (file_answered(text).split("\n") != views[1] or _badly_marked(text) or
                       doc_answered(text).split("\n") != views[2]):
        raise Unmarkable(next((x for x in (*b, *c) if _marker_like(x)), None))
    return text, conflicts


def _assembled(a: list[str], b: list[str], c: list[str], hs: list, groups: list, code: dict, tried: dict,
               inside: tuple) -> dict:
    """The merge's text as its groups of changes make it: each group's two sides, the file's and the Doc's lines of
    its stretch of the base; one of them where only it changed or both read alike, the units both put in at one place
    kept apart (`_both_added`, asked once a place, in `tried`), or a conflict. Returns each side's view, its
    conflicts answered by that side, with where each line came from (the base line -1 - n, or group n), the groups
    that left no line at each place, each line's place at its start and end in the base where it is a group's first
    or last, the segments to write and the conflicts."""
    views: dict = {1: [], 2: []}
    origin: dict = {1: [], 2: []}
    zero: dict = {1: collections.defaultdict(set), 2: collections.defaultdict(set)}
    ends: dict = {1: [], 2: []}
    segments: list = []
    at = {1: 0, 2: 0}  # where the group starts in the file's own text, and in the Doc's
    sides_of: dict = {}
    p = conflicts = 0

    def put(side: int, lines: list, mark: int, lo: int | None, hi: int | None) -> None:
        if not lines:
            zero[side][len(views[side])].add(mark)
        views[side] += lines
        origin[side] += [mark] * len(lines)
        ends[side] += [(lo if k == 0 else None, hi if k == len(lines) - 1 else None) for k in range(len(lines))]

    for n, g in enumerate(groups + [{"lo": len(a), "hi": len(a), "hs": [], "conflict": False, "even": False}]):
        for side in (1, 2):
            views[side] += a[p:g["lo"]]
            origin[side] += [-1 - i for i in range(p, g["lo"])]
            ends[side] += [(i, i + 1) for i in range(p, g["lo"])]
            at[side] += g["lo"] - p
        if segments and len(segments[-1]) == 1:
            segments[-1][0].extend(a[p:g["lo"]])
        else:
            segments.append([a[p:g["lo"]]])
        if n == len(groups):
            break
        lines = {}
        for side in (1, 2):
            q, got = g["lo"], []
            for k in g["hs"]:
                if hs[k][0] in (0, side):
                    got += a[q:hs[k][1]] + hs[k][3]
                    q = hs[k][2]
            lines[side] = got + a[q:g["hi"]]
        y, z = lines[1], lines[2]
        sides = {hs[k][0] for k in g["hs"]} - {0}
        plain = code[1].isdisjoint(range(at[1], at[1] + len(y))) and code[2].isdisjoint(range(at[2], at[2] + len(z)))
        one = None
        if y == z or (not g["conflict"] and sides <= {1}):
            one = y
        elif not g["conflict"] and sides == {2}:
            one = z
        elif not g["conflict"] and plain and _blanks_folded(y, b[at[1] - 1:at[1]], b[at[1] + len(y):][:1]) == \
                _blanks_folded(z, c[at[2] - 1:at[2]], c[at[2] + len(z):][:1]):
            one = y
        elif not g["conflict"] and g["lo"] == g["hi"]:  # both put lines in at one place
            if not plain or g["lo"] in inside[0] or \
                    g["lo"] in inside[1] and all(x[:1] and x[0].strip() for x in (y, z)):
                # inside a code block or a unit, or both going on from a unit's last line: both, the file's first,
                # what they share once (`merge3`), as the lines of one unit; the units' check below takes it or not
                k = next((i for i, (u, v) in enumerate(zip(y, z)) if u != v), min(len(y), len(z)))
                e = next((i for i, (u, v) in enumerate(zip(reversed(y[k:]), reversed(z[k:]))) if u != v),
                         min(len(y), len(z)) - k)
                one = y + z[k:len(z) - e]
            else:
                key = (g["lo"], tuple(y), tuple(z))
                if key not in tried:
                    tried[key] = _both_added(views[1], y, z, b[at[1] + len(y):], OURS)
                one = tried[key][0] if not tried[key][1] else None
        if one is not None:
            for side in (1, 2):
                put(side, one, n, g["lo"], g["hi"])
            segments[-1][0].extend(one)
        else:
            put(1, y, n, g["lo"], g["hi"])
            put(2, z, n, g["lo"], g["hi"])
            segments.append([y, z])
            sides_of[n] = (y, z, at[1], at[2])
            g["conflict"] = True
            conflicts += 1
        at[1], at[2], p = at[1] + len(y), at[2] + len(z), g["hi"]
    return {"views": views, "origin": origin, "zero": zero, "ends": ends, "segments": segments,
            "conflicts": conflicts, "sides": sides_of, "size": len(a)}


def _untorn(groups: list, done: dict, spans: dict) -> list | None:
    """The groups with the first conflict whose side starts or ends inside a unit of that side's own text, a row the
    file added after a table's rows, widened to take in the base lines of that unit, or the group next to it where
    none stands between, so that each side kept reads whole: None where no conflict is so. `spans` holds the units
    of the file's text (1) and of the Doc's (2), a table's rows one."""
    for n, (y, z, f, d) in sorted(done["sides"].items()):
        g = groups[n]
        back = max([at - s for side, at in ((1, f), (2, d)) for s, e in spans[side] if s < at < e], default=0)
        on = max([e - at - len(x) for side, at, x in ((1, f, y), (2, d, z)) for s, e in spans[side]
                  if s < at + len(x) < e], default=0)
        if not back and not on:
            continue
        groups = [dict(x) for x in groups]
        lo, hi = g["lo"], g["hi"]
        if back and n and groups[n - 1]["hi"] == lo:
            lo = groups[n - 1]["lo"]
        elif back:
            lo = max(lo - back, groups[n - 1]["hi"] if n else 0)
        if on and n + 1 < len(groups) and groups[n + 1]["lo"] == hi:
            hi = groups[n + 1]["hi"]
        elif on:
            hi = min(hi + on, groups[n + 1]["lo"] if n + 1 < len(groups) else done["size"])
        if (lo, hi) == (g["lo"], g["hi"]):
            continue
        gs = [k for k in range(max(n - 1, 0), min(n + 2, len(groups)))
              if k == n or lo <= groups[k]["lo"] and groups[k]["hi"] <= hi]
        joined = {"lo": lo, "hi": hi, "hs": sorted(x for k in gs for x in groups[k]["hs"]), "conflict": True,
                  "even": False}
        return _closed([x for k, x in enumerate(groups) if k not in gs] + [joined])
    return None


def _wrong_units(done: dict, groups: list, hs: list, keys: set, spans: list, b: list[str], c: list[str],
                 a: list[str]) -> list:
    """The groups of changes that made a unit wrong in either side's view of the merge, as sets of their indexes: a
    unit that is no unit of the base, the file or the Doc (`keys`), at the level of `held`, nor the merge of changes
    of both sides that all stand inside one unit of the base (`spans`); a line with words the view holds more
    often than either side does; and (the tenth repair) content doubled or lost: a line a side's changes took out
    that the view holds beside the new line `_near` it they put in (paired one for one, most alike first) more often
    than any text holds the two, and, with no
    conflict, a line held other than as often as the base holds it with each side's change of that count made."""
    bad = []
    most = collections.Counter(b) | collections.Counter(c)
    counts = [collections.Counter(x for x in t if x.strip()) for t in (a, b, c)]
    # a line a side's changes take out and a new line `_near` it they put in, paired one for one, most alike first
    edited, olds = set(), set(a)
    for s in (1, 2):
        out = sorted({a[i] for h in hs if h[0] == s for i in range(h[1], h[2]) if a[i].strip()})
        put = sorted({y for h in hs if h[0] == s for y in h[3] if y.strip()} - olds)
        if len(out) * len(put) > NEAR_MOVES:
            continue
        free_x, free_y = set(out), set(put)
        for _, x, y in sorted((-difflib.SequenceMatcher(None, x, y, autojunk=False).ratio(), x, y)
                              for x in out for y in put if _near(x, y)):
            if x in free_x and y in free_y:
                edited.add((x, y))
                free_x.discard(x)
                free_y.discard(y)
    for side in (1, 2):
        view, origin, zero = done["views"][side], done["origin"][side], done["zero"][side]
        us, got, _ = _unit_keys("\n".join(view))
        for u, key in zip(us, got):
            if key in keys or u["kind"] == ("front",):
                continue
            m0, m1 = u["map"]
            gs = {o for o in origin[m0:m1] if o >= 0} | {g for k in range(m0, m1 + 1) for g in zero.get(k, ())}
            lines = [-1 - o for o in origin[m0:m1] if o < 0]
            first, last = done["ends"][side][m0][0], done["ends"][side][m1 - 1][1]
            extent = (groups[origin[m0]]["lo"] if first is None else first,
                      groups[origin[m1 - 1]]["hi"] if last is None else last, u["kind"][0])
            if _inside_one(gs, extent, groups, hs, spans):
                continue
            bad.append((gs, lines))
        held = collections.Counter(view)
        for x, n in held.items():  # both sides putting a line in, each at its place, may hold it twice (I3)
            if x.strip() and n > max(most[x], counts[0][x] + sum(max(t[x] - counts[0][x], 0) for t in counts[1:])):
                bad.append(({origin[k] for k, y in enumerate(view) if y == x and origin[k] >= 0}, []))
        for x, y in edited:  # an edited line and the line it was, both kept: content doubled
            if held[x] and held[y] and held[x] + held[y] > max(t[x] + t[y] for t in counts):
                bad.append(({origin[k] for k, z in enumerate(view) if z in (x, y) and origin[k] >= 0},
                            [i for i, z in enumerate(a) if z == x]))
        if done["conflicts"]:
            continue
        ca, cb, cc = counts
        for x in set(held) | set(ca) | set(cb) | set(cc):  # with no conflict: each line's count made by both sides
            if not x.strip():
                continue
            db, dc = cb[x] - ca[x], cc[x] - ca[x]
            alike = min(abs(db), abs(dc)) if db * dc > 0 else 0
            if held[x] not in {ca[x] + db + dc - (k if db > 0 else -k) for k in range(alike + 1)}:
                bad.append(({origin[k] for k, z in enumerate(view) if z == x and origin[k] >= 0},
                            [i for i, z in enumerate(a) if z == x]))
    return bad


def _inside_one(gs: set, extent: tuple, groups: list, hs: list, spans: list) -> bool:
    """Whether a unit is the merge of changes of both sides, none a conflict, inside one unit of the base: a unit of
    its kind whose stretch of the base the unit's lines span, start to end (`extent`), and the changes all stand in,
    none put in before its first line apart from it: a code block or a paragraph whose lines each side changed
    apart."""
    if not gs or any(groups[g]["conflict"] for g in gs):
        return False
    if {hs[k][0] for g in gs for k in groups[g]["hs"]} - {0} != {1, 2}:
        return False
    lo, hi = min(groups[g]["lo"] for g in gs), max(groups[g]["hi"] for g in gs)
    start, end = min(lo, extent[0]), max(hi, extent[1])
    # lines put in at a unit's first line that end with a blank line stand before it, not in it: two code blocks
    # both put in above a paragraph, merged as the lines of one unit, which lost the Doc's fences (the tenth repair)
    return any(start <= s <= lo and hi <= e <= end and kind == extent[2] and
               not any(groups[g]["lo"] == groups[g]["hi"] == s and hs[k][3] and not hs[k][3][-1].strip()
                       for g in gs for k in groups[g]["hs"]) for s, e, kind in spans)


def _widened(groups: list, hs: list, bad: list) -> list:
    """The groups of changes with those that made the first wrong unit one conflict; where that is one group already
    a conflict, or one side's alone, or none, the groups next to it too, so each turn the conflicts grow."""
    gs, lines = set(bad[0][0]), bad[0][1]  # one a turn: the indexes hold for the groups as they were
    if len(gs) == 1 and (groups[min(gs)]["conflict"] or len({hs[k][0] for k in groups[min(gs)]["hs"]} - {0}) < 2):
        gs |= {x for x in (min(gs) - 1, min(gs) + 1) if 0 <= x < len(groups)}
    elif not gs:
        lo, hi = (min(lines), max(lines) + 1) if lines else (0, 0)
        gs = {max([k for k, g in enumerate(groups) if g["hi"] <= lo] or [0]),
              min([k for k, g in enumerate(groups) if g["lo"] >= hi] or [len(groups) - 1])}
    joined = {"lo": min(groups[g]["lo"] for g in gs), "hi": max(groups[g]["hi"] for g in gs),
              "hs": sorted(k for g in gs for k in groups[g]["hs"]), "conflict": True, "even": False}
    return _closed([g for k, g in enumerate(groups) if k not in gs] + [joined])


def _parted(view: list[str], ends: dict, texts: tuple) -> list[str]:
    """The merged lines with a blank line put between two units the merge left with none (the fifth repair, item 3:
    a list the Doc added, whose blank line before it went with the file's delete of the paragraph above it, stood
    against the heading above), where the two lines met only in the merge: base lines between them deleted, so that
    the first ends before the second starts in the base, no text holds the two side by side, and the blank line
    changes no unit at the level of `held`. Two items or two rows are never parted."""
    pairs = {p for t in texts for p in zip(t, t[1:])}
    us, keys, _ = _unit_keys("\n".join(view))
    out, added = list(view), 0
    for u, v in zip(us, us[1:]):
        k = v["map"][0]
        if k != u["map"][1] or {u["kind"][0], v["kind"][0]} in ({"item"}, {"row"}) or not k or \
                (view[k - 1], view[k]) in pairs:
            continue
        e, s = ends[1][k - 1][1], ends[1][k][0]
        if e is None or s is None or e >= s:
            continue
        trial = out[:k + added] + [""] + out[k + added:]
        if _unit_keys("\n".join(trial))[1] == keys:
            out, added = trial, added + 1
    return out


def _unit_keys(text: str) -> tuple[list, list, list]:
    """A text's units; each at the level of `held`, its reading and what the Doc holds beyond it; and the lines
    holding words of each."""
    us = units(text)[0]
    return us, list(zip([reading(u) for u in us], held(us))), [{x.strip() for x in u["src"] if x.strip()} for u in us]


def _in_order(R: list, S: list) -> dict:
    """{index in S: index in R}: the units of two texts paired by `pair`, a pair of near words moved to a unit of S
    left between its neighbouring pairs whose words are nearer still, as `pair` takes the first near unit, so a
    paragraph changed among near-equal ones is paired with its own (the seventh repair, item 2); then the units left
    between two pairs paired in order, one for one, where both runs are as long and each two are of one kind: a
    unit whose words all changed, which `pair` leaves alone, stands for the unit at its place (the sixth repair,
    items 1 to 3). Last, a
    unit left and one left of the other text, of one kind, that share a line with words and share none with any
    other unit left: a code block of two lines with one changed, too far apart for `pair`."""
    got = pair(R, S)[0]

    def ratio(r: dict, s: dict) -> float:
        return matcher(texts(r["tokens"]), texts(s["tokens"])).ratio()
    order = sorted(got)
    for n, j in enumerate(order):  # a near pair moved to a unit left between its neighbours that is nearer still
        k = got[j]
        if loose(R[k]) == loose(S[j]) or R[k].get("opaque"):
            continue
        lo, hi = (order[n - 1] if n else -1), (order[n + 1] if n + 1 < len(order) else len(S))
        best = max(((ratio(R[k], S[i]), i) for i in range(lo + 1, hi) if i not in got and i != j and
                    S[i]["kind"][0] == R[k]["kind"][0]), default=(0.0, j))
        if best[0] > ratio(R[k], S[j]):
            got[best[1]] = got.pop(j)
            order[n] = best[1]
    out, used = dict(got), set(got.values())
    ends = [(-1, -1)] + sorted(got.items()) + [(len(S), len(R))]
    for (s0, r0), (s1, r1) in zip(ends, ends[1:]):
        if r0 < r1 and s1 - s0 == r1 - r0 > 1:
            for d in range(1, s1 - s0):
                if r0 + d not in used and S[s0 + d]["kind"][0] == R[r0 + d]["kind"][0]:
                    out[s0 + d] = r0 + d

    def lines(u: dict) -> set:
        return {x.strip() for x in u.get("src") or [] if any(c.isalnum() for c in x)}
    free = [k for k in range(len(R)) if k not in set(out.values())]
    near = {j: [k for k in free if R[k]["kind"][0] == S[j]["kind"][0] and lines(R[k]) & lines(S[j])]
            for j in range(len(S)) if j not in out}
    for j, ks in near.items():
        if len(ks) == 1 and sum(ks[0] in x for x in near.values()) == 1:
            out[j] = ks[0]
    return out


def _both_added(before: list[str], y: list[str], z: list[str], after: list[str],
                answer: str | None) -> tuple[list[str], int]:
    """Lines the file (`y`) and the Doc (`z`) both added at one place, between the merged lines `before` and the
    file's lines `after`: see `merge_b`."""
    def read(lines: list[str]) -> list:
        us = units("\n".join(before + lines + after))[0]
        return list(zip([reading(u) for u in us], held(us)))

    ry, rz = read(y), read(z)
    if ry == rz:
        return y, 0
    k = 0
    while k < min(len(ry), len(rz)) and ry[k] == rz[k]:
        k += 1
    m = 0
    while m < min(len(ry), len(rz)) - k and ry[-1 - m] == rz[-1 - m]:
        m += 1
    want = ry[:len(ry) - m] + rz[k:len(rz) - m] + ry[len(ry) - m:]
    p = next((i for i, (u, v) in enumerate(zip(y, z)) if u != v), min(len(y), len(z)))
    s = next((i for i, (u, v) in enumerate(zip(reversed(y[p:]), reversed(z[p:]))) if u != v), min(len(y), len(z)) - p)
    mid = z[p:len(z) - s]
    while mid and not mid[0].strip():
        mid = mid[1:]
    while mid and not mid[-1].strip():
        mid = mid[:-1]
    cut = len(y)
    while cut and not y[cut - 1].strip():
        cut -= 1
    for lines in (y[:cut] + [""] + mid + y[cut:], y[:cut] + mid + y[cut:], y + z[p:len(z) - s], y + z[p:]):
        if read(lines) == want:
            return lines, 0
    # The Doc's units first, where only that order keeps each as its side gives it: an item the Doc added to the
    # list above, where the file put a quote after the list (the fifth repair, item 1)
    want = ry[:k] + rz[k:len(rz) - m] + ry[k:len(ry) - m] + ry[len(ry) - m:]
    head, tail, mine, theirs = y[:p], y[len(y) - s:] if s else [], y[p:len(y) - s], z[p:len(z) - s]

    def core(lines: list[str]) -> list[str]:
        k, n = 0, len(lines)
        while k < n and not lines[k].strip():
            k += 1
        while n > k and not lines[n - 1].strip():
            n -= 1
        return lines[k:n]
    for lines in (head + theirs + mine + tail, head + theirs + [""] + mine + tail, z + y[p:],
                  head + core(theirs) + [""] + core(mine) + tail, head + core(theirs) + core(mine) + tail):
        if read(lines) == want:
            return lines, 0
    if answer:
        return (y if answer == OURS else z), 1
    return [f"<<<<<<< {OURS}", *y, "=======", *z, f">>>>>>> {THEIRS}"], 1


def same_reading_kept(merged: str, conflicts: int) -> tuple[str, int]:
    """R7's first addition (PD-005): a place both sides changed is no conflict when the two versions read the same,
    unit for unit, kind, state, words and styles; the file's lines are kept there. So a file's change that meets its
    own writing coming back, after a write another writer's edit kept from the state (R2) or after a crash between
    the Doc's write and the state's, merges."""
    if not conflicts:
        return merged, conflicts
    lines, out, k, left = merged.split("\n"), [], 0, conflicts
    while k < len(lines):
        if lines[k] != f"<<<<<<< {OURS}":
            out.append(lines[k])
            k += 1
            continue
        mid = next((j for j in range(k + 1, len(lines)) if lines[j] == "======="), None)
        end = next((j for j in range(mid + 1, len(lines)) if lines[j].startswith(f">>>>>>> {THEIRS}")), None) \
            if mid is not None else None
        if end is None or any(x.startswith(("<<<<<<< ", ">>>>>>> ")) for x in lines[k + 1:mid] + lines[mid + 1:end]):
            out.append(lines[k])
            k += 1
            continue
        mine, theirs = "\n".join(lines[k + 1:mid]), "\n".join(lines[mid + 1:end])
        if [reading(u) for u in units(mine)[0]] == [reading(u) for u in units(theirs)[0]]:
            out += lines[k + 1:mid]
            left -= 1
        else:
            out += lines[k:end + 1]
        k = end + 1
    return "\n".join(out), left


def _stop_blocks(p: list[str], m: list[str]) -> list | None:
    """The stop's blocks in its marked text `m`, the carried text `p` with each block put in: for each, where in `p`
    its lines start and end, and the lines put in before and after them; None where `m` is not so. Read first by
    the markers themselves, the file's side of each block `p`'s own lines there, then, as before, by a diff of the
    two texts. The markers first (the sixth repair, item 4): a Doc's side that repeats the lines of the file's
    side, a paragraph the Doc read into a table above it, misled the diff, and the merge of the marked text it fell
    back on wrote one conflict inside another, two `=======` lines in one block."""
    blocks, i, k = [], 0, 0
    while k < len(m):
        if m[k] == f"<<<<<<< {OURS}":
            start, k = i, k + 1
            while k < len(m) and m[k] != "=======" and i < len(p) and m[k] == p[i]:
                i, k = i + 1, k + 1
            end = next((j for j in range(k, len(m)) if m[j].startswith(f">>>>>>> {THEIRS}")), None)
            if k >= len(m) or m[k] != "=======" or end is None:
                break
            blocks.append((start, i, [f"<<<<<<< {OURS}"], m[k:end + 1]))
            k = end + 1
        elif i < len(p) and m[k] == p[i]:
            i, k = i + 1, k + 1
        else:
            break
    else:
        if i == len(p):
            return blocks
    ops = matcher(p, m).get_opcodes()
    if any(tag != "equal" and tag != "insert" for tag, *_ in ops):
        return None
    blocks, opened = [], None
    for tag, i1, i2, j1, j2 in ops:
        if tag != "insert":
            continue
        new = m[j1:j2]
        if opened is None and f"<<<<<<< {OURS}" in new:
            k = new.index(f"<<<<<<< {OURS}")
            if any(x.startswith(f">>>>>>> {THEIRS}") for x in new[k:]):  # a block whose file side is empty
                blocks.append((i1, i1, new[:k + 1], new[k + 1:]))
            else:
                opened = (i1, new)
        elif opened is not None:
            blocks.append((opened[0], i1, opened[1], new))
            opened = None
    rebuilt = list(p)
    for a, b, head, tail in reversed(blocks):
        rebuilt[a:b] = head + rebuilt[a:b] + tail
    return None if opened is not None or rebuilt != m else blocks


def _moved_out(a: list[str], b: list[str], p: list[str], blocks: list, strict: bool = False) -> bool:
    """Whether a move of the file's (`_moves`), a line it deleted at one place and put in at another, the same or
    `_near` it, has one place inside a stop's stretch, or its blank lines around, which the block may take in, and
    one outside: `blocks` as `_stop_blocks` gives them, their places in the carried text `p`, whose stretch the carry
    left as the base holds it. `strict`, for blocks `_wider` took wider, which `_placed` puts no line beside them
    in: the stretch alone, and a line put in at its edge outside it (the nineteenth repair)."""
    hs = _changes(a, b, p)
    moves = _moves(a, hs)[1]
    if not moves:
        return False
    ops = matcher(p, a).get_opcodes()

    def base_at(i: int) -> int:
        for tag, i1, i2, j1, j2 in ops:
            if i1 <= i < i2 or i == i2 == len(p):
                return j1 + i - i1 if tag == "equal" else j1
        return len(a)
    for s, e, _, _ in blocks:
        lo, hi = base_at(s), base_at(e - 1) + 1 if e > s else base_at(s)
        while not strict and lo and not a[lo - 1].strip():
            lo -= 1
        while not strict and hi < len(a) and not a[hi].strip():
            hi += 1
        for _, _, ks, *_ in moves:
            inside = {hs[k][1] < hi and lo < hs[k][2] or hs[k][1] == hs[k][2] and
                      (lo < hs[k][1] < hi if strict else lo <= hs[k][1] <= hi) for k in ks}
            if len(inside) > 1:
                return True
    return False


STOP_GROWS = 3  # the times S3 widens a stop's blocks by one unit on each side (`_with_stops`) before its last resort


def _with_stops(base: str, local: str, stop: Conflict, theirs: str) -> tuple[str, int, str]:
    """How a carry's stop is written to the file (the nineteenth repair), the file changed or not: the file's change
    merged with the stretches carried (`stop.partial`) by `merge_b`, then each stopped stretch's block put back
    around the lines the merge left there, the file's own lines now, and the Doc's side as the carry wrote it, so a
    file change inside a stopped stretch stands above its `=======`, never as a conflict inside a conflict. The
    text is then held to S1 and S2 (`_write_fault`) as `_apart` writes it, before anything is written: taking the
    file's side of every block gives the file's side of that merge; no unit, a table's rows one, stands in two
    places, and no line reads as a kind no text gives it. S3: where it fails, each block is taken to the whole units
    of the carried text it starts or ends in, then one more unit on each side, up to `STOP_GROWS` times, blocks that
    meet made one; last, one conflict of the file's whole text against the Doc's (`_last_resort`). As (the text,
    its conflicts, the Doc's text in the file's lines for `pending`)."""
    doc = doc_answered(stop.marked)
    if not _atomic_changed(base, local, doc) <= _atomic_changed(base, local, stop.partial):
        # a table of the atomic rule that the Doc changed in a stopped stretch, which the merge with the carried
        # stretches alone leaves as the file holds it: one conflict, the file against the Doc's side (the eighteenth
        # repair: the Doc deleted a row in a stretch the carry stopped, and the table stood outside the markers)
        return _last_resort(base, local, doc, theirs)
    merged = merge_b(base, local, stop.partial)[0]
    p, m = stop.partial.split("\n"), stop.marked.split("\n")
    blocks = _stop_blocks(p, m)
    if blocks is None or _moved_out(base.split("\n"), local.split("\n"), p, blocks):
        # the blocks not found as the carry wrote them; or a line the file moved out of a stopped stretch or into
        # one, edited or not, which the merge with the carry's stretch unchanged makes apart from the block (the
        # ninth repair): one conflict, the file against the Doc's side
        return _last_resort(base, local, doc, theirs)
    line = next((x for x in (*local.split("\n"), *doc.split("\n")) if x == f"<<<<<<< {OURS}" or
                 x.startswith(f">>>>>>> {THEIRS}")), None)
    if line is not None:  # a side's own line read as a marker line by the readers of the marked file (I5)
        raise Unmarkable(line)
    want, a, b = file_answered(merged), base.split("\n"), local.split("\n")
    for grow in range(STOP_GROWS + 1):
        wide = _wider(p, blocks, grow, theirs) if grow or _torn(p, blocks) else blocks
        if grow and _moved_out(a, b, p, wide, True):  # taken wider, a block takes in one end of a file's move
            continue
        text = _placed(merged, p, wide)
        if text is not None and _sides_kept(base, local, doc, text):
            text = _apart(_flat(text))
            if _write_fault(text, want, base, local, theirs, doc) is None:
                return text, text.split("\n").count(f"<<<<<<< {OURS}"), doc
    return _last_resort(base, local, doc, theirs)


def _last_resort(base: str, local: str, doc: str, theirs: str) -> tuple[str, int, str]:
    """S3's last resort (the nineteenth repair): one conflict, the file's whole text against the Doc's in the file's
    lines (`_whole_conflict`), or, where that Doc's side fails S2 (`_write_fault`), as the carry wrote a unit of it,
    against the Doc's own text. As `_with_stops` gives it."""
    for other in (doc, theirs):
        text = _apart(_whole_conflict(local, other)[0])
        # against the Doc's own text it is written though S2 fails (a unit both sides' texts cut at a blank line,
        # a code block's): S1 holds there, each side's view that side's text whole, `local` and `theirs`
        if _write_fault(text, local, base, local, theirs, other) is None or other is theirs:
            return text, text.split("\n").count(f"<<<<<<< {OURS}"), other
    raise AssertionError("unreachable")


def _torn(p: list[str], blocks: list) -> bool:
    """Whether a stop's block, in the carried text `p`, starts or ends inside a unit of it, a table's rows one and a
    tight list's items one."""
    return any(s < x < e for s, e, _ in _unit_spans(p, True) for a, b, _, _ in blocks for x in (a, b))


def _wider(p: list[str], blocks: list, grow: int, theirs: str) -> list:
    """A stop's blocks (`_stop_blocks`) in the carried text `p`, each taken to the edges of the units of `p` it
    starts or ends inside, a table's rows one and a tight list's items one (S2: a stop inside a table or a list
    covers all of it), then `grow` units more on each side; blocks that then meet are one.
    A block so taken holds, below its `=======`, the Doc's lines of its whole stretch: the carried lines it took in
    and the Doc's side of each block inside it, with the blank lines the carry wrote around them, but for one
    between two table lines that the Doc's text `theirs` holds side by side, a delimiter row as any other, and with
    one put between a table line and a line with words of no table that it does not hold so (the carry writes a
    stopped stretch's units apart, so a row it stopped stood apart from the header it took in, and a paragraph
    after a block glued to the row above the block)."""
    def key(x: str) -> str:
        return "|-|" if _DELIM_ROW.match(x.strip()) else x
    t = [key(x) for x in theirs.split("\n")]
    side_by_side = set(zip(t, t[1:]))
    spans = [(s, e) for s, e, _ in _unit_spans(p, True)]
    out: list = []
    for a, b, head, tail in blocks:
        lo, hi = a, b
        for s, e in spans:
            lo, hi = s if s < lo < e else lo, e if s < hi < e else hi
        for _ in range(grow):
            lo = max([s for s, e in spans if e <= lo and any(x.strip() for x in p[s:e])] or [0])
            hi = min([e for s, e in spans if s >= hi and any(x.strip() for x in p[s:e])] or [len(p)])
        if out and lo < out[-1][1]:
            out[-1][1], out[-1][2] = max(hi, out[-1][1]), out[-1][2] + [(a, b, head, tail)]
        else:
            out.append([lo, hi, [(a, b, head, tail)]])
    wide = []
    for lo, hi, inner in out:
        if len(inner) == 1 and inner[0][:2] == (lo, hi):
            wide.append(inner[0])
            continue
        doc, q, closer = [], lo, None
        for a, b, head, tail in inner:
            end = next(k for k, x in enumerate(tail) if x.startswith(f">>>>>>> {THEIRS}"))
            doc += p[q:a] + head[:head.index(f"<<<<<<< {OURS}")] + tail[1:end] + tail[end + 1:]
            closer, q = closer or tail[end], b
        doc += p[q:hi]
        doc = [x for k, x in enumerate(doc) if x or not 0 < k < len(doc) - 1 or not (
            doc[k - 1].lstrip().startswith("|") and (key(doc[k - 1]), key(doc[k + 1])) in side_by_side)]
        doc = [y for k, x in enumerate(doc) for y in ([""] if k and x.strip() and doc[k - 1].strip() and (
            x.lstrip().startswith("|") != doc[k - 1].lstrip().startswith("|")) and
            (key(doc[k - 1]), key(x)) not in side_by_side else []) + [x]]
        wide.append((lo, hi, [f"<<<<<<< {OURS}"], ["=======", *doc, closer]))
    return wide


def _placed(merged: str, p: list[str], blocks: list) -> str | None:
    """The merge's text with each stop's block (`_stop_blocks`, `_wider`) put in, built on the merge's two views:
    each block's stretch of the carried text `p`, joined with every conflict of the merge whose Doc's lines stand in
    it, is one block whose file's side is the merge's file's view of that stretch, widened to the units of that view
    it starts or ends inside, a table's rows one and a tight list's items one, and whose Doc's side is the Doc's lines
    of the stretch, the carried lines with each stop's Doc's side in place. So taking the file's side of every block
    gives the merge's file's view, line for line (S1), and no block stands inside another or inside one of the
    merge's. None where the blocks' lines would not stand apart in the file's view."""
    F, at_f, D, conf = [], [], [], []  # the two views, where each file's line comes from; each conflict
    side = 0
    for x in merged.split("\n"):
        if x == f"<<<<<<< {OURS}":
            side = 1
            conf.append([[], [], None, len(F), len(D)])  # its sides, its closer, its places in the two views
        elif side == 1 and x == "=======":
            side = 2
        elif side and x.startswith(f">>>>>>> {THEIRS}"):
            side, conf[-1][2] = 0, x
        elif side == 0:
            F.append(x), at_f.append(("o", len(D))), D.append(x)
        elif side == 1:
            conf[-1][0].append(x), F.append(x), at_f.append(("c", len(conf) - 1))
        else:
            conf[-1][1].append(x), D.append(x)
    image: list = [None] * len(D)  # each line of the Doc's view: its line in `p`
    for tag, i1, i2, j1, j2 in matcher(p, D).get_opcodes():
        if tag == "equal":
            image[j1:j2] = range(i1, i2)

    def gap(d0: int, d1: int) -> tuple[int, int]:  # the stretch of `p` the Doc's view's lines d0 to d1 stand in
        lo = max([image[j] + 1 for j in range(d0) if image[j] is not None] or [0])
        hi = min([image[j] for j in range(d1, len(D)) if image[j] is not None] or [len(p)])
        return lo, max(lo, hi)
    spans = [gap(c[4], c[4] + len(c[1])) for c in conf]

    def p_of(k: int) -> tuple[int, int]:  # the stretch of `p` a line of the file's view stands for: its own line,
        # or, a line the file changed or put in, or one of a conflict's, the stretch between its neighbours' lines
        kind, n = at_f[k]
        return spans[n] if kind == "c" else gap(n, n + 1) if image[n] is None else (image[n], image[n] + 1)

    def meet(s0: int, e0: int, s1: int, e1: int) -> bool:
        return s0 < e1 and s1 < e0 or s0 == e0 and s1 < s0 < e1 or s1 == e1 and s0 < s1 < e0 or s0 == e0 == s1 == e1

    units_f = _unit_spans(F, True)

    def whole(f1: int, f2: int) -> tuple[int, int]:  # f1 to f2 widened to the file's view's units they cut
        for s, e, _ in units_f:
            f1, f2 = s if s < f1 < e else f1, e if s < f2 < e else f2
        return f1, f2

    def lines_of(r: list) -> list[int]:  # a line the file put in where a block of nothing stands is beside it
        return [k for k in range(len(F)) if meet(r[0], r[1], *p_of(k)) and not r[0] == r[1] == p_of(k)[0] == p_of(k)[1]]
    regions = [[a, b, [n]] for n, (a, b, _, _) in enumerate(blocks)]
    for _ in range(len(F) + len(p) + 2):
        regions.sort(key=lambda r: (r[0], r[1]))
        joined: list = []
        for r in regions:
            if joined and meet(joined[-1][0], joined[-1][1], r[0], r[1]):
                joined[-1] = [min(joined[-1][0], r[0]), max(joined[-1][1], r[1]), joined[-1][2] + r[2]]
            else:
                joined.append(r)
        regions, grew = joined, False
        for r in regions:  # a conflict of the merge that meets the stretch is in it by its lines (`p_of`)
            if ks := lines_of(r):
                f1, f2 = whole(min(ks), max(ks) + 1)
                for q in map(p_of, range(f1, f2)):
                    if q[0] < r[0] or q[1] > r[1]:
                        r[0], r[1], grew = min(r[0], q[0]), max(r[1], q[1]), True
        if not grew:
            break
    else:
        return None
    places = []
    for r in regions:
        taken = {n for n, (s, e) in enumerate(spans) if meet(r[0], r[1], s, e)}
        ks = lines_of(r) + [conf[n][3] for n in taken if not conf[n][0]]
        f1, f2 = whole(min(ks), max(ks) + 1) if lines_of(r) else (min(ks), min(ks)) if ks else \
            (next((k for k in range(len(F)) if (q := p_of(k))[0] >= r[1] and q[1] > r[0]), len(F)),) * 2
        places.append((f1, f2, r, taken))
    places.sort(key=lambda x: x[:2])
    if any(f1 < places[n - 1][1] for n, (f1, _, _, _) in enumerate(places) if n):
        return None
    taken = set().union(*(x[3] for x in places))
    out, k = [], 0

    def plain(j0: int, j1: int) -> None:  # the file's view's lines j0 to j1 outside every block, as the merge has them
        for j in range(j0, j1 + 1):
            for n, c in enumerate(conf):
                if n not in taken and not c[0] and c[3] == j:
                    taken.add(n)
                    out.extend([f"<<<<<<< {OURS}", "=======", *c[1], c[2]])
            if j < j1:
                kind, n = at_f[j]
                if kind == "o":
                    out.append(F[j])
                elif n not in taken and (not j or at_f[j - 1] != ("c", n)):
                    out.extend([f"<<<<<<< {OURS}", *conf[n][0], "=======", *conf[n][1], conf[n][2]])
    for f1, f2, (lo, hi, inner), _ in places:
        plain(k, f1)
        doc, q, closer = [], lo, None
        for a, b, head, tail in (blocks[n] for n in sorted(inner)):
            end = next(n for n, x in enumerate(tail) if x.startswith(f">>>>>>> {THEIRS}"))
            doc += p[q:a] + head[:head.index(f"<<<<<<< {OURS}")] + tail[1:end] + tail[end + 1:]
            closer, q = closer or tail[end], b
        out += [f"<<<<<<< {OURS}", *F[f1:f2], "=======", *doc, *p[q:hi], closer]
        k = f2
    plain(k, len(F))
    return "\n".join(out)


def _unit_spans(lines: list[str], lists: bool = False) -> list[tuple[int, int, str]]:
    """A text's units by its reading, each (its first line, past its last, its kind), a table's rows one, and with
    `lists` the items of one list with no blank line between them one too."""
    spans: list = []
    for u in units("\n".join(lines))[0]:
        s, e = u["map"]
        if spans and spans[-1][1] == s and spans[-1][2] == u["kind"][0] and (u["kind"][0] == "row" or
                                                                         lists and u["kind"][0] == "item"):
            spans[-1] = (spans[-1][0], e, u["kind"][0])
        else:
            spans.append((s, e, u["kind"][0]))
    return spans


def _write_fault(text: str, want: str, base: str, local: str, theirs: str, doc: str) -> str | None:
    """What of S1 and S2 a text with conflict markers, as `sync` or `pull` writes it, breaks (the nineteenth repair),
    read from the texts alone, never from the matching that built its blocks; None where it holds. S1, the file kept
    whole: the file's view, every block answered with its file's side, holds the lines with words of `want` in its
    order and no other: the file's text with the Doc's changes merged where no conflict is; and no line with words
    stands in a side's view more often than that side's text holds it with the other side's change of that count
    made, the Doc's text `doc` in the file's lines (I2's bound). S2, whole units: in each
    side's view no unit, a table's rows one, stands partly in a block and partly outside it or in another, and no
    unit of that side's own text (the file's `local`, the Doc's export `theirs`) whose lines with words the view
    holds once stands so; and no line with words reads as a kind of unit that no text, `base`, `local` or `theirs`,
    gives it where one holds it, nor, a line of no text that opens with no `|`, as a row: a row glued under an item,
    a row apart from its table, a paragraph glued under a table."""
    if _badly_marked(text) is not None:
        return "S2: markers that do not read back"
    views: dict = {1: ([], []), 2: ([], [])}
    side, n = 0, 0
    for x in text.split("\n"):
        if x == f"<<<<<<< {OURS}":
            side, n = 1, n + 1
        elif side == 1 and x == "=======":
            side = 2
        elif side and x.startswith(f">>>>>>> {THEIRS}"):
            side = 0
        else:
            for s in (1, 2):
                if side in (0, s):
                    views[s][0].append(x)
                    views[s][1].append(n if side else 0)
    if [x for x in views[1][0] if x.strip()] != [x for x in want.split("\n") if x.strip()]:
        return "S1: the file's side of every block is not the file's text merged"
    a, b, c = (collections.Counter(t.split("\n")) for t in (base, local, doc))
    for s, own, other in ((1, b, c), (2, c, b)):
        x = next((x for x, n in collections.Counter(views[s][0]).items() if x.strip() and
                  n > max(own[x], own[x] + other[x] - a[x])), None)
        if x is not None:
            return f"S1: {x!r} more often in side {s}'s view than its text holds it"
    known: dict = collections.defaultdict(set)
    spans = {t: _unit_spans(t.split("\n")) for t in (base, local, theirs)}  # each text read once
    for t in (base, local, theirs):
        lines = t.split("\n")
        for s, e, kind in spans[t]:
            for k in range(s, e):
                known[lines[k]].add(kind)
    for s, own in ((1, local), (2, theirs)):
        lines, place = views[s]
        for s0, e0, kind in _unit_spans(lines):
            if len(set(place[s0:e0])) > 1:
                return f"S2: a unit of side {s}'s view stands in two places: {lines[s0]!r}"
            bad = next((x for x in lines[s0:e0] if x.strip() and kind not in known.get(x, ()) and
                        (x in known or kind == "row" and not x.lstrip().startswith("|"))), None)
            if bad is not None:
                return f"S2: {bad!r} reads as a {kind} in side {s}'s view, as no text reads it"
        mine, held = own.split("\n"), collections.Counter(lines)
        once = {x for x, k in collections.Counter(mine).items() if k == 1 and held[x] == 1 and x.strip()}
        where = {x: place[k] for k, x in enumerate(lines) if x in once}
        for s0, e0, _ in spans[own]:
            if len({where[x] for x in mine[s0:e0] if x in once}) > 1:
                return f"S2: a unit of side {s}'s own text stands in two places: {mine[s0]!r}"
    return None


def _sides_kept(base: str, mine: str, theirs: str, merged: str) -> bool:
    """I2 for a text the stop's blocks were put in after the merge (`_with_stops`), whose Doc's side is the Doc's
    text of the stop's marked text: each side's view of `merged`, its conflicts answered by that side, is that side's
    text with some of the other side's changes made, none touching one of its own, counted line for line
    (`_with_some`): the carry's block is placed by its own lines, not by the merge's changes."""
    a, b, c = base.split("\n"), mine.split("\n"), theirs.split("\n")
    hs = _changes(a, b, c)
    return all(_with_some(a, hs, side, view.split("\n"))
               for side, view in ((1, file_answered(merged)), (2, doc_answered(merged))))


def _with_some(a: list[str], hs: list, side: int, view: list[str]) -> bool:
    """Whether `view` holds, line for line with words, the lines of the base `a` with every change of `side`
    (`_changes`) made and some of the other side's that share no base line with one of its own, the two changes of
    a move of the other side's (`_moves`) made both or neither; lines both put in at one place may stand in either
    order, as may a change and its copy one line on (`_slides`), so the lines are counted, not placed: a side taken
    whole never doubles, drops or misreports a line."""
    def count(lines) -> collections.Counter:
        return collections.Counter(x for x in lines if x.strip())
    want = count(view)
    want.subtract(count(a))
    one = {}  # a move of the other side's, its two changes, is one option (the ninth repair)
    for m in _moves(a, hs)[3 - side]:
        if hs[m[4]][0] == hs[m[5]][0] == 3 - side:
            one[m[5]] = one.get(m[4], m[4])
    options: dict = {}
    for n, h in enumerate(hs):
        if h[0] in (0, side):
            want.subtract(count(h[3]))
            want.update(count(a[h[1]:h[2]]))
            continue
        delta = options.setdefault(one.get(n, n), collections.Counter())
        if delta is not None and any(_meet(h[1:4], k[1:4]) and not h[1] == h[2] == k[1] == k[2] for k in hs
                                     if k[0] == side):
            options[one.get(n, n)] = None  # touching one of its own: never made, either half
            continue
        if delta is not None:
            delta.update(count(h[3]))
            delta.subtract(count(a[h[1]:h[2]]))
    options = [{x: n for x, n in o.items() if n} for o in options.values() if o is not None]
    need = {x: n for x, n in want.items() if n}
    options = [o for o in options if o]
    if len(options) > 12:  # too many to try each subset: those that bear on a line still wanted, all
        options = [o for o in options if set(o) & set(need)]
        total = collections.Counter()
        for o in options:
            total.update(o)
        return {x: n for x, n in total.items() if n} == need
    for k in range(1 << len(options)):
        total = collections.Counter()
        for n, o in enumerate(options):
            if k >> n & 1:
                total.update(o)
        if {x: n for x, n in total.items() if n} == need:
            return True
    return False


def _whole_conflict(mine: str, theirs: str) -> tuple[str, int]:
    """One conflict, the file's text against the Doc's, but for the lines both open and end with, cut at a blank
    line so that no unit is torn: each side kept is that side's text whole."""
    end = "\n" if mine.endswith("\n") else ""
    y, z = mine.removesuffix("\n").split("\n"), theirs.removesuffix("\n").split("\n")
    n = max([k for k in range(min(len(y), len(z)) + 1) if y[:k] == z[:k] and (k == 0 or y[k - 1] == "")])
    m = max([k for k in range(min(len(y), len(z)) - n + 1) if (k == 0 or y[-k:] == z[-k:] and y[-k] == "")])
    out = y[:n] + [f"<<<<<<< {OURS}", *y[n:len(y) - m], "=======", *z[n:len(z) - m], f">>>>>>> {THEIRS}"]
    return "\n".join(out + y[len(y) - m:]) + end, 1


def _flat(text: str) -> str:
    """A text whose conflicts nest, a merge's conflict inside a stop's block or one around it, written as one
    conflict per outermost block: above `=======` the file's side of everything inside it, below the Doc's, so that
    keeping either side gives that side's text and no marker line is left. A text without nesting is returned as it
    is."""
    lines = text.split("\n")
    if not any(_inside(lines, k) for k, x in enumerate(lines) if x == f"<<<<<<< {OURS}"):
        return text
    out, k = [], 0
    while k < len(lines):
        if lines[k] != f"<<<<<<< {OURS}":
            out.append(lines[k])
            k += 1
            continue
        mine, theirs, closer, k = _block(lines, k)
        out += [f"<<<<<<< {OURS}", *mine, "=======", *theirs, closer]
    return "\n".join(out)


def _inside(lines: list[str], k: int) -> bool:
    """Whether the block opened at line k holds another, or stands inside one."""
    depth = 0
    for x in lines[:k]:
        depth += x == f"<<<<<<< {OURS}"
        depth -= x.startswith(f">>>>>>> {THEIRS}") and depth > 0
    if depth:
        return True
    depth = 0
    for x in lines[k:]:
        if x == f"<<<<<<< {OURS}":
            depth += 1
            if depth > 1:
                return True
        elif x.startswith(f">>>>>>> {THEIRS}"):
            depth -= 1
            if not depth:
                return False
    return False


def _block(lines: list[str], k: int) -> tuple[list[str], list[str], str, int]:
    """The block opened at line k, its blocks inside it answered: the file's side and the Doc's side of it, its
    closing line, and the line after it. A block never closed runs to the end, closed by a plain closing line."""
    mine, theirs, side, k = [], [], 1, k + 1
    while k < len(lines):
        x = lines[k]
        if x == f"<<<<<<< {OURS}":
            m, t, _, k = _block(lines, k)
            (mine if side == 1 else theirs).extend(m if side == 1 else t)
            continue
        k += 1
        if x == "=======" and side == 1:
            side = 2
        elif x.startswith(f">>>>>>> {THEIRS}"):
            return mine, theirs, x, k
        else:
            (mine if side == 1 else theirs).append(x)
    return mine, theirs, f">>>>>>> {THEIRS}", k


def _apart(text: str) -> str:
    """A text with its conflicts written so that whatever takes a block's place, either side or a third text, reads
    apart from its neighbours as the side did: where a side opens or ends with a blank line, or one stands beside
    the block, the blank line goes outside the markers next to a neighbour that is not itself blank, and none stays
    at a side's ends; a block at the text's end is followed by its last line end. Keeping a side that is empty then
    leaves two blank lines, or one at the file's start or end, which reads the same (`_spaced_alike`). But a block
    last in the text whose file's side is empty keeps the blank line above inside the Doc's side, since the file's
    side kept is a change the Doc then takes, and a blank line last would go with it; a third text there opens with
    its own. Lines with no blank line between them, list items, stay as they are, and so does a side's blank line
    at an edge where the file's side kept runs on from its neighbour with none."""
    lines, out, k = text.split("\n"), [], 0
    while k < len(lines):
        j = next((x for x in range(k + 1, len(lines)) if lines[x] == "======="), None) \
            if lines[k] == f"<<<<<<< {OURS}" else None
        e = next((x for x in range(j + 1, len(lines)) if lines[x].startswith(f">>>>>>> {THEIRS}")), None) \
            if j is not None else None
        if e is None:
            out.append(lines[k])
            k += 1
            continue
        sides = [lines[k + 1:j], lines[j + 1:e]]
        last = e + 1 == len(lines) or (e + 2 == len(lines) and lines[e + 1] == "")
        above = (bool(out) and out[-1] == "") or any(x and x[0] == "" for x in sides)
        below = (not last and lines[e + 1] == "") or any(x and x[-1] == "" for x in sides)
        above = above or (below and not any(x.strip() for x in sides[0] + sides[1]))  # nothing kept: part both
        # never a blank line outside where the file's side kept runs on from its neighbour with none, two items of
        # one list: the Doc's blank line stays in the Doc's side (the tenth repair, item 2)
        mine = sides[0]
        above = above and (not out or out[-1] == "" or mine[:1] == [""] or not mine and (last or lines[e + 1] == ""))
        below = below and (last or lines[e + 1] == "" or mine[-1:] == [""] or not mine and (not out or out[-1] == ""))
        for x in sides:
            while above and x and x[0] == "":
                del x[0]
            while below and x and x[-1] == "":
                x.pop()
        if last and above and not any(y.strip() for y in sides[0]):  # at the end, the file's side empty and kept
            while out and out[-1] == "":  # leaves no blank line last: the blank goes inside the Doc's side
                out.pop()
            sides = [[""] + x if any(y.strip() for y in x) else x for x in sides]
        elif above and out and out[-1] != "":
            out.append("")
        out += [lines[k], *sides[0], "=======", *sides[1], lines[e]]
        k = e + 1
        if last:
            out.append("")
            break
        if below and lines[k] != "":
            out.append("")
    return "\n".join(out)


def _spaced_alike(a: str, b: str) -> bool:
    """Two texts that differ only in the blank lines that stand between units, outside every unit's own lines, and
    read the same: a conflict's empty side kept where `_apart` put blank lines outside the markers. Each unit's
    lines are compared line for line, so a blank line added inside a unit, a code block's or an HTML block's,
    whose reading drops it, is a change."""
    def lines(t: str) -> list:
        us, ls = units(t)
        inside = {}
        for n, u in enumerate(us):
            for k in range(*u["map"]):
                inside.setdefault(k, n)
        return [(inside.get(k), x) for k, x in enumerate(ls) if k in inside or x.strip()]
    return a != b and lines(a) == lines(b) and \
        [(u["kind"], u["tokens"]) for u in units(a)[0]] == [(u["kind"], u["tokens"]) for u in units(b)[0]]


def _moved_b(args, out: dict, md: Path, state: dict, text: str, verb: str) -> int | None:
    """Before a command of rules 2 writes the file: it is read again, and other bytes than at the command's start are
    exit 3 (PD-005, R2), nothing written."""
    if read_group(md, state, missing_ok=True) == text:
        return None
    return _finish(args, out, EXIT_MOVED, "refused_file_changed", written=False, pushed=False, errors=[
        f"{verb} refused: {who(md, state)} changed while the command ran; nothing written, run it again"])


def _whole_b(args, out: dict, md: Path, verb: str, cause: str) -> int:
    """The one stop that is whole (PD-005, R5): the Doc's body emptied of words; nothing written. Exit 3, refused,
    as every `refused_*` is and `--help` says (the thirteenth repair: the twelfth made it exit 2, which `--help` and
    docs/agents.md give to a conflict or markers an agent resolves)."""
    return _finish(args, out, EXIT_MOVED, "refused_doc_emptied", written=False, pushed=False, errors=[
        f"{verb} refused: {cause} since the last sync, and an emptied Doc is not merged line by line; `md2gdoc pull "
        f"--force {md}` writes the Doc's text, empty, into the file, `md2gdoc sync --replace {md}` the file's into "
        f"the Doc; nothing written"])


def _unmarkable_b(args, out: dict, md: Path, state: dict, verb: str, line: str | None) -> int:
    """A conflict the markers cannot be written around so that they read back as written (I5, `Unmarkable`): a line
    of the file's or the Doc's own text would be read as a marker line, or, `line` None, the markers would not read
    back as the merge's two sides for another cause, and no line is named. Exit 2, nothing written."""
    why = (f"the line {line!r}, of the file's or the Doc's own text, would be read as a marker line; nothing written. "
           f"Reword that line on one side and run it again" if line is not None else
           "its markers would not read back as the two sides the merge made; nothing written. Run it again after "
           "a change on one side")
    return _finish(args, out, EXIT_CONFLICT, "conflict_unmarkable", written=False, pushed=False, errors=[
        f"{verb} refused: both sides changed one place, and the conflict cannot be marked in {who(md, state)}: "
        f"{why}, or take the Doc's side of each conflict with `md2gdoc pull --force {md}`"])


def _conflict_b(args, out: dict, md: Path, state: dict, text: str, local: str, merged: str, answered: str,
                theirs: str, base: str, steps: list, footer, conflicts: int, causes: list[str], verb: str,
                raw: str | None = None) -> int:
    """A sync or pull of rules 2 that ends in a conflict: the file written with its markers, `pending` as PD-004 has it,
    its `local` the Doc's text in the file's lines (`answered`), its `snapshot` Google's export as read (`raw`; `theirs`
    is the Doc's text without its control characters, which the markers take), exit 2. An unattended run writes neither
    side. Every text so written is held to S1 and S2 first (`_write_fault`, the nineteenth repair; a carry's stop, which
    names its `causes`, by `_with_stops`, which wrote it), and one that fails is S3's last resort (`_last_resort`); its
    places are the blocks it holds."""
    want = file_answered(merged)  # S1's text: the merge's file's view, as `merge_b` made it, before it is laid out
    merged = _apart(_flat(merged))
    if (line := _badly_marked(merged)) is not None:
        return _unmarkable_b(args, out, md, state, verb, line)
    if not causes and _write_fault(merged, want, base, local, theirs, answered) is not None:
        merged, _, answered = _last_resort(base, local, answered, theirs)
    conflicts = merged.split("\n").count(f"<<<<<<< {OURS}")
    held = split_footer(text, state["doc_id"])[0]
    changes = diff(held, merged, f"{md} (local)", f"{md} (merged, with markers)")
    why = f" ({'; '.join(dict.fromkeys(causes))})" if causes else ""
    places = f"conflict: {conflicts} place{'s' if conflicts > 1 else ''}{why}"
    if getattr(args, "unattended", False):
        return _finish(args, out, EXIT_CONFLICT, "conflict", conflicts=conflicts, written=False, pushed=False,
                       diff_file=changes, lines=[changes] if args.dry_run else [], errors=[
                           f"{places}; an unattended run writes neither {who(md, state)} nor the Doc: run "
                           f"`md2gdoc {verb} {md}` by hand, which writes both versions to the file between "
                           f"<<<<<<< {OURS} and >>>>>>> {THEIRS}"])
    if not args.dry_run:
        if (code := _moved_b(args, out, md, state, text, verb)) is not None:
            return code
        write_group(md, with_footer(merged, footer), state)
        state[PENDING] = {"local": answered, "snapshot": theirs if raw is None else raw, "base": _base_id(state),
                          "steps": _steps_b(steps, base, local, merged)}
        if marker_lines(text):  # marker lines the file held before this command wrote its own: text (`markers_left`)
            state[PENDING]["markers"] = marker_lines(text)
        save_state(md, state)  # `local`, `snapshot` and `version` as they were: the base moves when a sync ends
    return _finish(args, out, EXIT_CONFLICT, "conflict", conflicts=conflicts, written=not args.dry_run,
                   pushed=False, diff_file=changes, lines=[changes] if args.dry_run else [], errors=[
                       f"{places}; {'would write' if args.dry_run else 'wrote'} both versions to {who(md, state)} "
                       f"between <<<<<<< {OURS} and >>>>>>> {THEIRS}; nothing pushed. Remove the markers, keeping "
                       f"the lines you want, and sync again"])


def sync_b(args, drive, md: Path, state: dict, out: dict, text: str) -> int:
    """`sync` on a state of rules 2: each side against its own last text; the Doc's change carried into the file's
    own lines; both changes merged; the file's change written to the Doc by `push_b`, R6's writer, which raises Stale
    where Google refuses its batch as planned on an older revision: `cmd_sync` then begins again (R1)."""
    doc_id = state["doc_id"]
    local, file_footer = split_footer(text, doc_id)
    if (waits := pending(state)) and _divider_left(local, waits):
        return _finish(args, out, EXIT_CONFLICT, "markers", errors=[
            f"sync refused: {who(md, state)} holds a `=======` line the last sync's markers left; remove it first"])
    want = footer_wanted(args, state, md)
    edits_only(args, state, md)  # remembered from this command on, whatever it goes on to write
    d = drive(args.account, args.scope)
    code, export, doc = read_doc(args, out, d, doc_id, "sync")
    if code is not None:
        return code
    theirs, doc_footer = split_footer(export, doc_id)
    # After a sync that marked a conflict (PD-004): the base is the Doc's text of that sync in the file's lines.
    base, snapshot, steps, held = state["local"], state["snapshot"], [], local
    if waits:
        for was, kept in waits["steps"]:
            local = put_back(was, kept, local)
        base, snapshot, steps = waits["local"], waits["snapshot"], waits["steps"]
        if _spaced_alike(local, base):  # an empty side kept: the Doc's text, spaced as the file holds it
            base = local
    if (code := marks_held(args, out, md, state, theirs, _marks_at_sync({"snapshot": snapshot}), "sync")) is not None:
        return code
    version = d.version(doc_id)
    file_changed, doc_changed = local != base, theirs != snapshot
    # Google's export, which the state stores and the writer and its guards read; the carry and the merge take the
    # Doc's text without its control characters, so none is written into the file (`controls_taken`, PT-088)
    raw, theirs, snapshot = theirs, controls_taken(theirs), controls_taken(snapshot)
    footer_ok = (file_footer is None) == (not want)  # the Doc's footer moves with its next write for a change
    if not file_changed and not doc_changed and footer_ok and local == held:
        if waits and not args.dry_run:  # every marked place holds the Doc's version: resolved, nothing to write
            state.update(version=version, snapshot=waits["snapshot"], local=base)  # as read, not converted
            del state[PENDING]
            save_state(md, state)
        return _finish(args, out, EXIT_OK, "in_sync", written=False, pushed=False,
                       lines=[f"in sync: neither {who(md, state)} nor the Doc changed since the last sync"])
    stop, carried = None, base
    if doc_changed:
        try:
            carried = _carry_b(base, snapshot, theirs, alone=not file_changed)
        except Conflict as c:
            c.marked = _tightened(c.marked, theirs)
            if c.marked is None and not getattr(args, "replace", False):
                return _whole_b(args, out, md, "sync", c.cause)
            if c.marked is None:  # R5: with --replace the file goes to the emptied Doc as it is
                file_changed, doc_changed = True, False
            else:
                stop, carried = c, c.marked
    # The Doc's text in the file's lines: the carried text, and where a stretch stopped, the Doc's side of it
    answered = doc_answered(carried) if stop is not None else carried
    try:
        if stop is not None:  # the file changed or not, each stop's block put back, held to S1 and S2 (the nineteenth
            # repair)
            merged, conflicts, answered = _with_stops(base, local, stop, theirs)
        elif not file_changed:  # the carried text, but a table the atomic rule holds that the Doc changed
            merged, conflicts = merge_b(base, local, carried)
        elif not doc_changed:
            merged, conflicts = local, 0
        else:
            merged, conflicts = same_reading_kept(*merge_b(base, local, carried))
    except Unmarkable as e:
        return _unmarkable_b(args, out, md, state, "sync", e.line)
    if (code := split_held(args, out, md, state, merged, "sync")) is not None:
        return code
    footer = footer_on(footer_for(want, file_footer, doc_footer, md=md, link=state["link"],
                                  fresh=file_changed or doc_changed or local != held), file_footer)  # the md's
    # level; the gdoc's own is given where the gdoc is written (`push_b`)
    if conflicts or stop is not None:
        causes = [x[4] for x in stop.stops] if stop is not None else []
        return _conflict_b(args, out, md, state, text, local, merged, answered, theirs, base, steps, footer,
                           conflicts, causes, "sync", raw)
    if args.dry_run:
        diff_file = diff(with_footer(held, file_footer), with_footer(merged, footer), f"{md} (local)",
                         f"{md} (merged)")
        how, diff_doc = {}, ""
        if file_changed:
            how = preview_b(args, state, export, doc, carried, merged, footer)
            if how:
                diff_doc = diff(with_footer(carried, doc_footer),
                                with_footer(merged, footer_on(footer, doc_footer, gdoc_level(doc_footer))),
                                f"{md} (Doc)", f"{md} (merged)")
                if how.get("write") == "refused" and not replace_instead(args, state, md):
                    return _refused_block(args, out, md, "sync", how["refusal"], theirs, merged, written=False,
                                          held=held_back(args, state, md), diff_file=diff_file, diff_doc=diff_doc)
                how.pop("key", None)  # a whole replace is --replace's (PD-006), or `replace_instead`'s, below
        how, said = _would_replace(md, how, theirs, merged)
        return _finish(args, out, EXIT_OK, "synced", written=False, pushed=False, diff_file=diff_file,
                       diff_doc=diff_doc, **how, errors=said, lines=[diff_file or f"{md} would not change",
                                                                     diff_doc or "the Doc would not change"])
    file_text = with_footer(merged, footer)
    if file_changed and file_text != text:  # PD-006's refusal writes neither side: found before the file is written
        how = preview_b(args, state, export, doc, carried, merged, footer)
        if how.get("write") == "refused" and not replace_instead(args, state, md):  # an earlier attempt's write
            # of the file put back (`_put_back`); where `avoid_whole_replace` is false, `push_b` replaces instead
            return _refused_block(args, out, md, "sync", how["refusal"], theirs, merged, written=False,
                                  left=_put_back(args)(), held=held_back(args, state, md))
    if (code := _moved_b(args, out, md, state, text, "sync")) is not None:
        return code
    out["written"] = file_text != text and _write_tracked(args, md, file_text, state)
    merged = _read_back(md, state, out["written"], file_text)
    if not file_changed:
        state.update(version=version, snapshot=raw, local=merged)
        state.pop(PENDING, None)
        save_state(md, state)
        return _finish(args, out, EXIT_OK, "synced", pushed=False, version=version,
                       lines=[f"synced {state['link']}: pulled, nothing to push"])
    return push_b(args, out, md, state, d, export, doc, carried, merged, footer, "synced",
                  f"synced {state['link']}: pulled, nothing to push",
                  undo=_put_back(args))


def _write_tracked(args, md: Path, text: str, state: dict) -> bool:
    """`write_group`, keeping for `_put_back` the bytes this run left in each file (`args.lineage`), and marking a
    file whose bytes before the write were not the run's own, a person's save between two attempts, `tainted`."""
    paths = group_paths(md, state)
    before = {p: p.read_bytes() if p.is_file() else None for p in paths}
    wrote = write_group(md, text, state)
    lineage, tainted = getattr(args, "lineage", None), getattr(args, "tainted", None)
    if lineage is not None and tainted is not None:
        for p in paths:
            if before[p] != lineage.get(p):
                tainted.add(p)
            lineage[p] = p.read_bytes() if p.is_file() else None
    return wrote


def _put_back(args):
    """For a refusal after this run wrote the group's files (Google's 400 in `push_b`, or PD-006's refusal on a later
    attempt of the retry rule): each file put back byte for byte as the run found it (`args.found`), where it still
    holds exactly what the run last wrote and no person changed it between the run's writes; any other file the run
    wrote is left as it stands, a person's save in it kept. Returns the files left so, which the message names."""
    def undo() -> list[Path]:
        left = []
        found, lineage = getattr(args, "found", None) or {}, getattr(args, "lineage", None) or {}
        for p, b in found.items():
            now = p.read_bytes() if p.is_file() else None
            if now == b:
                continue
            if p in getattr(args, "tainted", set()) or now != lineage.get(p):
                left.append(p)
            else:
                p.write_bytes(b)
        return left
    return undo


def _read_back(md: Path, state: dict, written: bool, file_text: str) -> str:
    """The file's body as the next command reads it, which is what `local` holds (PD-005, R2): after a write, the
    file read again, so a body the footer's rule reads otherwise than it was put, an empty body under a footer
    or a file group's joined text, is stored as it will be read."""
    return split_footer(read_group(md, state, missing_ok=True) if written else file_text, state["doc_id"])[0]


def pull_b(args, drive, md: Path, state: dict, out: dict, text: str) -> int:
    """`pull` on a state of rules 2: the Doc's change carried into the file's own lines, refused when the file
    changed. With `--force`, a changed file too: the Doc's change carried as by `pull` and merged with the file's,
    the Doc's side taken of a stretch the carry stops or both sides changed, every other line the file's; the state
    then holds the Doc's text in the file's lines as `local`, so what the file keeps of its own change goes to the
    Doc at the next sync. A Doc emptied of words, the stop that is whole, is written as the Doc's text."""
    doc_id = state["doc_id"]
    local, file_footer = split_footer(text, doc_id)
    want = footer_wanted(args, state, md)
    out.update(doc_id=doc_id, link=state["link"])
    # After a conflict (PD-004): the base is the Doc's text of that command in the file's lines, as for `sync_b`; a
    # file whose markers are still in is read with the Doc's side of each for --force, which takes that side
    base, snapshot, steps, mine = state["local"], state["snapshot"], [], local
    if (waits := pending(state)) and (args.force or not markers_left(text, state)):
        if markers_left(text, state):
            mine = doc_answered(local)
        else:
            for was, kept in waits["steps"]:
                mine = put_back(was, kept, mine)
        base, snapshot, steps = waits["local"], waits["snapshot"], waits["steps"]
        if _spaced_alike(mine, base):  # an empty side kept, as for `sync_b`
            base = mine
    changed = mine != base
    if changed and not args.force and not args.dry_run:
        return _finish(args, out, EXIT_MOVED, "refused_file_changed", errors=[
            f"pull refused: {who(md, state)} changed since the last sync; sync, or pull --force to take the Doc's "
            f"side where both changed"])
    d = drive(args.account, args.scope)
    code, export, _ = read_doc(args, out, d, doc_id, "pull")
    if code is not None:
        return code
    theirs, doc_footer = split_footer(export, doc_id)
    if (code := marks_held(args, out, md, state, theirs, _marks_at_sync({"snapshot": snapshot}), "pull")) \
            is not None:
        return code
    carried, whole = base, False
    # Google's export, which the state stores; the carry takes it without its control characters (as `sync_b`)
    raw, theirs, snapshot, changed_doc = theirs, controls_taken(theirs), controls_taken(snapshot), theirs != snapshot
    if changed_doc:
        try:
            carried = _carry_b(base, snapshot, theirs, alone=not changed)
        except Conflict as c:
            c.marked = _tightened(c.marked, theirs)
            if c.marked is None and not args.force:
                return _whole_b(args, out, md, "pull", c.cause)
            if c.marked is None:
                carried, whole = theirs, True
            elif args.force:
                carried = doc_answered(c.marked)  # the Doc's side of each stopped stretch
            else:  # each stop's block put back as `sync` puts it, held to S1 and S2 (the nineteenth repair)
                try:
                    marked, conflicts, answered = _with_stops(base, mine, c, theirs)
                except Unmarkable as e:
                    return _unmarkable_b(args, out, md, state, "pull", e.line)
                footer = footer_on(footer_for(want, file_footer, doc_footer, md=md, link=state["link"], fresh=True),
                                   file_footer)
                return _conflict_b(args, out, md, state, text, mine, marked, answered, theirs, base, steps, footer,
                                   conflicts, [x[4] for x in c.stops], "pull", raw)
    if not args.force and not changed and _atomic_changed(base, mine, carried):
        # the Doc changed a table the atomic rule holds (`_atomic`): the conflict sync gives (`merge_b`), never the
        # table merged inside, a cell lost in silence (the thirteenth repair, the eighteenth)
        try:
            merged, conflicts = merge_b(base, mine, carried)
        except Unmarkable as e:
            return _unmarkable_b(args, out, md, state, "pull", e.line)
        footer = footer_on(footer_for(want, file_footer, doc_footer, md=md, link=state["link"], fresh=True),
                           file_footer)
        return _conflict_b(args, out, md, state, text, mine, merged, carried, theirs, base, steps, footer,
                           conflicts, [], "pull", raw)
    # With --force, the file's own change merged with the Doc's, the Doc's side where both changed one place
    new = merge_b(base, mine, carried, THEIRS)[0] if args.force and changed and not whole else carried
    if (code := split_held(args, out, md, state, new, "pull")) is not None:
        return code
    footer = footer_on(footer_for(want, file_footer, doc_footer, md=md, link=state["link"], fresh=new != local),
                       file_footer, keep=new == local)  # a pull of no edit leaves the md's label as it is
    new_text = with_footer(new, footer)
    changes = diff(text, new_text, f"{md} (local)", f"{md} (Doc)")
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "pulled", diff=changes, written=False,
                       lines=[changes or f"{who(md, state)} already matches the Doc"])
    if (code := _moved_b(args, out, md, state, text, "pull")) is not None:
        return code
    written = new_text != text and write_group(md, new_text, state)
    state.update(version=d.version(doc_id), snapshot=raw,
                 local=_read_back(md, state, written, new_text) if new == carried else carried)
    state.pop(PENDING, None)
    save_state(md, state)
    return _finish(args, out, EXIT_OK, "pulled", written=written, version=state["version"],
                   lines=[f"pulled {who(md, state)}: {'changed' if written else 'unchanged'}"])


def push_cmd_b(args, drive, md: Path, state: dict, out: dict, text: str) -> int:
    """`push` on a state of rules 2: the file's change since `local` written to the Doc, refused when the Doc changed
    since `snapshot`."""
    doc_id = state["doc_id"]
    local, _ = split_footer(text, doc_id)
    want = footer_wanted(args, state, md)
    edits_only(args, state, md)  # remembered from this command on, whatever it goes on to write
    # After a conflict the Doc holds what `pending` read, not `snapshot`: the guard below refuses, and sync sends
    # the answer, never "nothing to push" for a file whose kept side the Doc does not hold
    if local == state["local"] and pending(state) is None:
        return _finish(args, out, EXIT_OK, "nothing_to_push", pushed=False,
                       lines=[f"nothing to push: {who(md, state)} matches the last sync"])
    d = drive(args.account, args.scope)
    code, export, doc = read_doc(args, out, d, doc_id, "push")
    if code is not None:
        return code
    if split_footer(export, doc_id)[0] != state["snapshot"]:
        return _finish(args, out, EXIT_MOVED, "refused_doc_changed", pushed=False, errors=[
            "push refused: the Doc changed since the last sync; pull or sync first"])
    footer = footer_for(want, md=md, link=state["link"], fresh=True)
    if args.dry_run:
        changes = diff(state["local"], local, f"{md} (last sync)", f"{md} (local)")
        how = preview_b(args, state, export, doc, state["local"], local, footer)
        if how.get("write") == "refused" and not replace_instead(args, state, md):
            return _refused_block(args, out, md, "push", how["refusal"], split_footer(export, doc_id)[0], local,
                                  held=held_back(args, state, md), diff=changes)
        how.pop("key", None)  # a whole replace is --replace's (PD-006), or `replace_instead`'s, below
        how, said = _would_replace(md, how, split_footer(export, doc_id)[0], local)
        return _finish(args, out, EXIT_OK, "pushed", pushed=False, diff=changes, **how, errors=said, lines=[changes])
    try:
        return push_b(args, out, md, state, d, export, doc, state["local"], local, footer, "pushed",
                      f"nothing to push: the Doc already holds {who(md, state)}'s text; what changed is what a Doc "
                      f"cannot hold, a fence's language or spelling")
    except Stale:  # the Doc moved since the read: push refuses a changed Doc, which the read again would show
        return _finish(args, out, EXIT_MOVED, "refused_doc_changed", pushed=False, errors=[
            "push refused: the Doc changed while writing, and nothing of the push was written; pull or sync first"])


# ---- R6's writer (PD-005): a file's change written inside the Doc's elements, by requests a measurement shows, else by
# the literal form; since PD-006 else by rewriting the smallest block that holds it, else refused, exit 3 (the block
# layer, after `_footer_link_as_doc`), the whole replace a run given --replace, or `replace_instead`'s in place of a
# refusal. The writer reads the Doc's units
# twice: as its export reads them (`units`), and as its `documents.get` holds them (`doc_units`), and pairs the two in
# order; it pairs the export's units with the file's last text by the carry's own pairing (`pair`), and diffs the file's
# last text with the new one by readings. Each change takes the first way R6's table gives for its row; a row with no
# measurement behind it raises `Whole` with the hole's name, and the push goes to the block layer (`plan_blocks`). No
# request is sent that the pilot or the record did not measure: every request kind sent is in WRITER_KINDS, and every
# batch's requests, each read as its shape in the Doc (`request_shapes`), are of SHAPES, the shapes the record proves on
# the model of a Doc (tests/test_docmodel.py), or since PD-006 inserts proven by their place and their classes of
# character apart (`proven`). A change is never cut inside a character (`clusters`), and a change of what the Doc holds
# beyond a unit's reading (`held`) is written, never passed over as no change.

WRITER_KINDS = ("insertText", "deleteContentRange", "updateTextStyle", "updateParagraphStyle",
                "createParagraphBullets", "deleteParagraphBullets", "insertTable", "insertTableRow", "deleteTableRow")
# Every reason a change is not written in place (PD-005, R6 "Every whole replace"), each the whole replace until
# PD-006 and its block's rewrite or a refusal since, `replace` and `take_over` alone the whole replace still, and
# `option` where `avoid_whole_replace` is false (`replace_instead`): the one place they are listed. A reason with `{}`
# names the change.
# A hole the design names (PD-005, W2 to W11): a change no request tested on Google writes in place yet. The hole's
# name is the reason's key (`Whole.key`), no longer in the words a person reads (PT-087).
HOLE = "{} (md2gdoc has no tested way yet to write just this change)"
WHOLE = {
    "replace": "a run given --replace",
    "option": "avoid_whole_replace is false, and the change can be written neither in place nor by its block's "
              "rewrite",
    "take_over": "the one-time upgrade of a file last synced by md2gdoc 0.1.0 to 0.2.0's way of syncing",
    "tick": "`tick: replace` asks the whole replace for a box's state",
    "new_block": "a new or moved code block, rule or quote ({}): no literal form of it is measured there",
    "footnote": "a footnote ({}): no request of the writer writes one",
    "image": "an image ({}): no request of the writer writes one",
    "W2": HOLE,
    "W3": HOLE,
    "W4": HOLE,
    "W5": HOLE,
    "W6": HOLE,
    "W8": HOLE,
    "W11": HOLE,
    "mapping": "the Doc's paragraphs do not read as its export's units ({})",
    "unproven": "a change the writer is not proven for ({})",
    "model": "a request no recorded case proves on the model of a Doc ({}), until a live run measures it",
    "held": "a change the Doc holds beyond the words and no request writes ({})",
    "formatting": "formatting set in the gdoc that the write would lose ({})",
}
# A batch Google refuses for another reason than a stale revision is exit 3 naming its first request, the state as it
# was (R6, "The batch"): the writer sends no image, the one refusal R6 answers by the whole replace.
# The request shapes the writer sends (`request_shapes`): each proven by the record, where the model of a Doc
# (tests/test_docmodel.py) gives at least one recorded request list holding it as Google did and none otherwise; the
# live run's steps (tests/roundtrip/live, every run of each) count as recorded ones. A batch holding another shape
# goes to the block layer (WHOLE["model"]), its insert's classes proven apart from their place since PD-006
# (`proven`); tests/test_docmodel.py holds this set equal to what the record and
# the live run prove and writes it again with `python3 tests/test_docmodel.py shapes`. The sixth live run's stage 9
# (PT-059, tests/roundtrip/live/item-N1a.json, item-N1c.json and item-N2.json, runs A and B) added five shapes, each
# measured right above the footer's heading label alone (`_new_before`, `_new_table` beside `_label_next`), though
# none names the label: `\nw\n` at an empty paragraph's start, and `w\n\n` at a heading's start, each proving that
# place for any empty paragraph or heading, and through INSERT_PLACES every class of character already proven in a
# paragraph of that kind; NORMAL_TEXT over paragraphs that stand between a heading, or the gdoc's start, and a
# heading; and `insertTable` at an empty paragraph between a paragraph and a heading. Only those recipes send them.
SHAPES = frozenset({
    ('createParagraphBullets', 'BULLET_ARROW3D_CIRCLE_SQUARE', 'para', 'paras', 'empty', 'edge', ''),
    ('createParagraphBullets', 'BULLET_ARROW_DIAMOND_DISC', 'para', 'paras', 'empty', 'edge', ''),
    ('createParagraphBullets', 'BULLET_ARROW_DIAMOND_DISC', 'para', 'paras', 'empty', 'empty', ''),
    ('createParagraphBullets', 'BULLET_ARROW_DIAMOND_DISC', 'para', 'text', 'code', 'empty', ''),
    ('createParagraphBullets', 'BULLET_ARROW_DIAMOND_DISC', 'para', 'text', 'edge', 'empty', ''),
    ('createParagraphBullets', 'BULLET_ARROW_DIAMOND_DISC', 'para', 'text', 'empty', 'empty', ''),
    ('createParagraphBullets', 'BULLET_CHECKBOX', 'bullet', 'paras', 'empty', 'empty', ''),
    ('createParagraphBullets', 'BULLET_CHECKBOX', 'bullet', 'text', 'bullet', 'bullet', ''),
    ('createParagraphBullets', 'BULLET_CHECKBOX', 'bullet', 'text', 'empty', 'bullet', ''),
    ('createParagraphBullets', 'BULLET_CHECKBOX', 'para', 'paras', 'empty', 'empty', ''),
    ('createParagraphBullets', 'BULLET_CHECKBOX', 'para', 'text', 'box', 'box', ''),
    ('createParagraphBullets', 'BULLET_CHECKBOX', 'para', 'text', 'box', 'empty', ''),
    ('createParagraphBullets', 'BULLET_CHECKBOX', 'para', 'text', 'bullet', 'bullet', ''),
    ('createParagraphBullets', 'BULLET_CHECKBOX', 'para', 'text', 'empty', 'box', ''),
    ('createParagraphBullets', 'BULLET_CHECKBOX', 'para', 'text', 'empty', 'edge', ''),
    ('createParagraphBullets', 'BULLET_CHECKBOX', 'para', 'text', 'empty', 'empty', ''),
    ('createParagraphBullets', 'BULLET_DIAMONDX_ARROW3D_SQUARE', 'para', 'paras', 'empty', 'edge', ''),
    ('createParagraphBullets', 'BULLET_DIAMONDX_HOLLOWDIAMOND_SQUARE', 'para', 'paras', 'empty', 'edge', ''),
    ('createParagraphBullets', 'BULLET_DIAMOND_CIRCLE_SQUARE', 'para', 'paras', 'empty', 'edge', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'bullet', 'text', 'bullet', 'bullet', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'bullet', 'text', 'bullet', 'empty', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'paras', 'empty', 'edge', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'text', 'edge', 'empty', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'text', 'edge', 'heading', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'text', 'empty', 'bullet', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'text', 'empty', 'edge', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'text', 'empty', 'empty', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'text', 'empty', 'para', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'text', 'heading', 'empty', ''),
    ('createParagraphBullets', 'BULLET_LEFTTRIANGLE_DIAMOND_DISC', 'para', 'paras', 'empty', 'edge', ''),
    ('createParagraphBullets', 'BULLET_STAR_CIRCLE_SQUARE', 'para', 'paras', 'empty', 'edge', ''),
    ('createParagraphBullets', 'NUMBERED_DECIMAL_ALPHA_ROMAN', 'para', 'paras', 'empty', 'empty', ''),
    ('createParagraphBullets', 'NUMBERED_DECIMAL_ALPHA_ROMAN', 'para', 'paras', 'heading', 'empty', ''),
    ('createParagraphBullets', 'NUMBERED_DECIMAL_ALPHA_ROMAN', 'para', 'text', 'empty', 'bullet', ''),
    ('deleteContentRange', '', 'box', 'paras', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'box', 'paras', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'box', 'paras', 'edge', 'plain', 'styled'),
    ('deleteContentRange', '', 'box', 'paras', 'edge', 'styled', 'link'),
    ('deleteContentRange', '', 'box', 'paras', 'plain', 'edge', 'edge'),
    ('deleteContentRange', '', 'box', 'paras', 'plain', 'plain', 'edge'),
    ('deleteContentRange', '', 'box', 'part', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'box', 'part', 'plain', 'edge', 'plain'),
    ('deleteContentRange', '', 'box', 'part', 'plain', 'plain', 'plain'),
    ('deleteContentRange', '', 'box', 'part', 'plain', 'plain', 'styled'),
    ('deleteContentRange', '', 'box', 'text', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'box', 'text', 'edge', 'edge', 'styled'),
    ('deleteContentRange', '', 'bullet', 'paras', 'edge', 'edge', 'link'),
    ('deleteContentRange', '', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'bullet', 'paras', 'edge', 'edge', 'styled'),
    ('deleteContentRange', '', 'bullet', 'paras', 'edge', 'link', 'link'),
    ('deleteContentRange', '', 'bullet', 'paras', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'bullet', 'paras', 'plain', 'plain', 'edge'),
    ('deleteContentRange', '', 'bullet', 'part', 'edge', 'link', 'plain'),
    ('deleteContentRange', '', 'bullet', 'part', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'bullet', 'part', 'link', 'link', 'link'),
    ('deleteContentRange', '', 'bullet', 'part', 'plain', 'edge', 'link'),
    ('deleteContentRange', '', 'bullet', 'part', 'plain', 'edge', 'plain'),
    ('deleteContentRange', '', 'bullet', 'part', 'plain', 'link', 'plain'),
    ('deleteContentRange', '', 'bullet', 'part', 'plain', 'plain', 'link'),
    ('deleteContentRange', '', 'bullet', 'part', 'plain', 'plain', 'plain'),
    ('deleteContentRange', '', 'bullet', 'part', 'plain', 'plain', 'styled'),
    ('deleteContentRange', '', 'bullet', 'part', 'plain', 'styled', 'link'),
    ('deleteContentRange', '', 'bullet', 'part', 'plain', 'styled', 'plain'),
    ('deleteContentRange', '', 'bullet', 'part', 'styled', 'plain', 'plain'),
    ('deleteContentRange', '', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'cell', 'part', 'edge', 'link', 'plain'),
    ('deleteContentRange', '', 'cell', 'part', 'edge', 'plain', 'link'),
    ('deleteContentRange', '', 'cell', 'part', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'cell', 'part', 'edge', 'plain', 'styled'),
    ('deleteContentRange', '', 'cell', 'part', 'plain', 'edge', 'link'),
    ('deleteContentRange', '', 'cell', 'part', 'plain', 'edge', 'plain'),
    ('deleteContentRange', '', 'cell', 'part', 'plain', 'edge', 'styled'),
    ('deleteContentRange', '', 'cell', 'part', 'plain', 'link', 'plain'),
    ('deleteContentRange', '', 'cell', 'part', 'plain', 'plain', 'link'),
    ('deleteContentRange', '', 'cell', 'part', 'plain', 'plain', 'plain'),
    ('deleteContentRange', '', 'cell', 'part', 'plain', 'plain', 'styled'),
    ('deleteContentRange', '', 'cell', 'part', 'plain', 'styled', 'plain'),
    ('deleteContentRange', '', 'cell', 'part', 'styled', 'plain', 'link'),
    ('deleteContentRange', '', 'cell', 'part', 'styled', 'plain', 'plain'),
    ('deleteContentRange', '', 'cell', 'text', 'edge', 'edge', 'link'),
    ('deleteContentRange', '', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'cell', 'text', 'edge', 'edge', 'styled'),
    ('deleteContentRange', '', 'closing shared HEADING_2', 'part', 'plain', 'edge', 'plain'),
    ('deleteContentRange', '', 'code', 'paras', 'edge', 'edge', 'styled'),
    ('deleteContentRange', '', 'code', 'paras', 'edge', 'plain', 'mark'),
    ('deleteContentRange', '', 'code', 'paras', 'edge', 'styled', 'styled'),
    ('deleteContentRange', '', 'code', 'paras', 'styled', 'edge', 'edge'),
    ('deleteContentRange', '', 'code', 'paras', 'styled', 'edge', 'styled'),
    ('deleteContentRange', '', 'code', 'paras', 'styled', 'styled', 'edge'),
    ('deleteContentRange', '', 'code', 'part', 'edge', 'styled', 'styled'),
    ('deleteContentRange', '', 'code', 'part', 'mark', 'styled', 'styled'),
    ('deleteContentRange', '', 'code', 'part', 'styled', 'edge', 'styled'),
    ('deleteContentRange', '', 'code', 'part', 'styled', 'styled', 'styled'),
    ('deleteContentRange', '', 'code', 'text', 'edge', 'edge', 'styled'),
    ('deleteContentRange', '', 'code', 'text', 'mark', 'edge', 'styled'),
    ('deleteContentRange', '', 'empty', 'paras', 'edge', 'edge', 'mark'),
    ('deleteContentRange', '', 'empty', 'paras', 'edge', 'plain', 'mark'),
    ('deleteContentRange', '', 'heading', 'paras', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'heading', 'paras', 'edge', 'edge', 'styled'),
    ('deleteContentRange', '', 'heading', 'paras', 'edge', 'plain', 'link'),
    ('deleteContentRange', '', 'heading', 'paras', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'heading', 'paras', 'edge', 'plain', 'styled'),
    ('deleteContentRange', '', 'heading', 'paras', 'plain', 'plain', 'edge'),
    ('deleteContentRange', '', 'heading', 'part', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'heading', 'part', 'edge', 'styled', 'styled'),
    ('deleteContentRange', '', 'heading', 'part', 'plain', 'edge', 'plain'),
    ('deleteContentRange', '', 'heading', 'part', 'plain', 'plain', 'plain'),
    ('deleteContentRange', '', 'heading', 'part', 'styled', 'edge', 'styled'),
    ('deleteContentRange', '', 'heading', 'part', 'styled', 'styled', 'styled'),
    ('deleteContentRange', '', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'ordered', 'paras', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'ordered', 'paras', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'ordered', 'paras', 'plain', 'edge', 'edge'),
    ('deleteContentRange', '', 'ordered', 'paras', 'plain', 'plain', 'edge'),
    ('deleteContentRange', '', 'ordered', 'part', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'ordered', 'part', 'plain', 'edge', 'plain'),
    ('deleteContentRange', '', 'ordered', 'part', 'plain', 'plain', 'plain'),
    ('deleteContentRange', '', 'para', 'paras', 'edge', 'edge', 'link'),
    ('deleteContentRange', '', 'para', 'paras', 'edge', 'edge', 'mark'),
    ('deleteContentRange', '', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'para', 'paras', 'edge', 'edge', 'styled'),
    ('deleteContentRange', '', 'para', 'paras', 'edge', 'plain', 'link'),
    ('deleteContentRange', '', 'para', 'paras', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'para', 'paras', 'edge', 'styled', 'plain'),
    ('deleteContentRange', '', 'para', 'paras', 'plain', 'edge', 'edge'),
    ('deleteContentRange', '', 'para', 'paras', 'plain', 'edge', 'plain'),
    ('deleteContentRange', '', 'para', 'paras', 'plain', 'plain', 'edge'),
    ('deleteContentRange', '', 'para', 'part', 'edge', 'link', 'plain'),
    ('deleteContentRange', '', 'para', 'part', 'edge', 'plain', 'link'),
    ('deleteContentRange', '', 'para', 'part', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'para', 'part', 'edge', 'plain', 'styled'),
    ('deleteContentRange', '', 'para', 'part', 'edge', 'styled', 'styled'),
    ('deleteContentRange', '', 'para', 'part', 'link', 'link', 'link'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'edge', 'link'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'edge', 'plain'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'edge', 'styled'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'link', 'link'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'link', 'plain'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'plain', 'link'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'plain', 'mark'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'plain', 'plain'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'plain', 'styled'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'styled', 'plain'),
    ('deleteContentRange', '', 'para', 'part', 'plain', 'styled', 'styled'),
    ('deleteContentRange', '', 'para', 'part', 'styled', 'styled', 'plain'),
    ('deleteContentRange', '', 'para', 'text', 'edge', 'edge', 'link'),
    ('deleteContentRange', '', 'para', 'text', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'para', 'text', 'edge', 'edge', 'styled'),
    ('deleteContentRange', '', 'quote', 'paras', 'edge', 'edge', 'mark'),
    ('deleteContentRange', '', 'quote', 'paras', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'quote', 'paras', 'plain', 'edge', 'edge'),
    ('deleteContentRange', '', 'quote', 'part', 'edge', 'plain', 'plain'),
    ('deleteContentRange', '', 'quote', 'part', 'plain', 'edge', 'plain'),
    ('deleteContentRange', '', 'quote', 'part', 'plain', 'plain', 'plain'),
    ('deleteContentRange', 'to the footer', 'bullet', 'paras', 'edge', 'plain', ''),
    ('deleteContentRange', 'to the footer', 'heading', 'paras', 'edge', 'plain', ''),
    ('deleteContentRange', 'to the footer', 'para', 'paras', 'edge', 'plain', ''),
    ('deleteContentRange', 'to the footer, a table in it', 'para', 'paras', 'edge', 'plain', ''),
    ('deleteContentRange', 'whole table', 'outside', '', '', '', ''),
    ('deleteParagraphBullets', '', 'box', 'paras', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'box', 'part', 'empty', 'box', ''),
    ('deleteParagraphBullets', '', 'box', 'part', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'box', 'text', 'box', 'box', ''),
    ('deleteParagraphBullets', '', 'box', 'text', 'box', 'empty', ''),
    ('deleteParagraphBullets', '', 'box', 'text', 'empty', 'box', ''),
    ('deleteParagraphBullets', '', 'box', 'text', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'bullet', 'paras', 'empty', 'edge', ''),
    ('deleteParagraphBullets', '', 'bullet', 'paras', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'bullet', 'part', 'empty', 'bullet', ''),
    ('deleteParagraphBullets', '', 'bullet', 'text', 'bullet', 'bullet', ''),
    ('deleteParagraphBullets', '', 'bullet', 'text', 'bullet', 'empty', ''),
    ('deleteParagraphBullets', '', 'bullet', 'text', 'code', 'empty', ''),
    ('deleteParagraphBullets', '', 'bullet', 'text', 'empty', 'bullet', ''),
    ('deleteParagraphBullets', '', 'code', 'text', 'code', 'edge', ''),
    ('deleteParagraphBullets', '', 'code', 'text', 'empty', 'code', ''),
    ('deleteParagraphBullets', '', 'empty', 'paras', 'para', 'empty', ''),
    ('deleteParagraphBullets', '', 'empty', 'text', 'edge', 'cell', ''),
    ('deleteParagraphBullets', '', 'empty', 'text', 'edge', 'code', ''),
    ('deleteParagraphBullets', '', 'empty', 'text', 'edge', 'edge', ''),
    ('deleteParagraphBullets', '', 'empty', 'text', 'para', 'code', ''),
    ('deleteParagraphBullets', '', 'empty', 'text', 'para', 'edge', ''),
    ('deleteParagraphBullets', '', 'heading', 'paras', 'para', 'empty', ''),
    ('deleteParagraphBullets', '', 'heading', 'paras', 'para', 'para', ''),
    ('deleteParagraphBullets', '', 'heading', 'text', 'heading', 'heading', ''),
    ('deleteParagraphBullets', '', 'heading', 'text', 'heading', 'para', ''),
    ('deleteParagraphBullets', '', 'heading', 'text', 'para', 'para', ''),
    ('deleteParagraphBullets', '', 'ordered', 'paras', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'ordered', 'part', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'ordered', 'part', 'empty', 'ordered', ''),
    ('deleteParagraphBullets', '', 'para', 'paras', 'edge', 'empty', ''),
    ('deleteParagraphBullets', '', 'para', 'paras', 'edge', 'para', ''),
    ('deleteParagraphBullets', '', 'para', 'paras', 'heading', 'ordered', ''),
    ('deleteParagraphBullets', '', 'para', 'paras', 'heading', 'para', ''),
    ('deleteParagraphBullets', '', 'para', 'paras', 'para', 'para', ''),
    ('deleteParagraphBullets', '', 'para', 'text', 'code', 'edge', ''),
    ('deleteParagraphBullets', '', 'para', 'text', 'edge', 'edge', ''),
    ('deleteParagraphBullets', '', 'para', 'text', 'edge', 'empty', ''),
    ('deleteParagraphBullets', '', 'para', 'text', 'empty', 'edge', ''),
    ('deleteParagraphBullets', '', 'para', 'text', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'para', 'text', 'heading', 'edge', ''),
    ('deleteTableRow', '', 'body row', '', '', 'body row', ''),
    ('deleteTableRow', '', 'body row', '', '', 'edge', ''),
    ('insertTable', '', 'empty', 'text', 'para', 'heading', ''),
    ('insertTable', '', 'empty', 'text', 'para', 'para', ''),
    ('insertTable', '', 'para', 'part', 'code', 'edge', ''),
    ('insertTable', '', 'para', 'part', 'empty', 'edge', ''),
    ('insertTable', '', 'para', 'part', 'heading', 'edge', ''),
    ('insertTableRow', 'above', 'body row', '', '', 'body row', ''),
    ('insertTableRow', 'above', 'body row', '', '', 'edge', ''),
    ('insertTableRow', 'below', 'body row', '', '', 'body row', ''),
    ('insertTableRow', 'below', 'body row', '', '', 'body row', 'foregroundColor,link,styled,underline,'
     'weightedFontFamily'),
    ('insertTableRow', 'below', 'body row', '', '', 'body row', 'foregroundColor,link,underline'),
    ('insertTableRow', 'below', 'body row', '', '', 'body row', 'foregroundColor,styled,weightedFontFamily'),
    ('insertTableRow', 'below', 'body row', '', '', 'edge', ''),
    ('insertTableRow', 'below', 'body row', '', '', 'edge', 'bold,foregroundColor,link,styled,underline,'
     'weightedFontFamily'),
    ('insertTableRow', 'below', 'body row', '', '', 'edge', 'bold,styled'),
    ('insertTableRow', 'below', 'body row', '', '', 'edge', 'foregroundColor,link,styled,underline,weightedFontFamily'),
    ('insertTableRow', 'below', 'body row', '', '', 'edge', 'foregroundColor,link,underline'),
    ('insertTableRow', 'below', 'body row', '', '', 'edge', 'foregroundColor,styled,weightedFontFamily'),
    ('insertTableRow', 'below', 'body row', '', '', 'edge', 'italic,styled'),
    ('insertTableRow', 'below', 'body row', '', '', 'edge', 'strikethrough,styled'),
    ('insertText', '\n', 'box', 'inside', 'plain', 'plain', ''),
    ('insertText', '\n', 'bullet', 'inside', 'plain', 'plain', ''),
    ('insertText', '\n', 'cell', 'inside', 'plain', 'plain', ''),
    ('insertText', '\n', 'code', 'inside', 'styled', 'styled', ''),
    ('insertText', '\n', 'code', 'start', 'edge', 'edge', ''),
    ('insertText', '\n', 'heading', 'inside', 'plain', 'plain', ''),
    ('insertText', '\n', 'ordered', 'inside', 'plain', 'plain', ''),
    ('insertText', '\n', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n', 'para', 'inside', 'link', 'link', ''),
    ('insertText', '\n', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', '\n', 'para', 'inside', 'styled', 'styled', ''),
    ('insertText', '\n', 'quote', 'inside', 'plain', 'plain', ''),
    ('insertText', '\n\nw astral', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw astral,format', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw format', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw letter', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw mark', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw nbsp', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw space', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw spaces', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw tab', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw', 'code', 'end', 'styled', 'edge', ''),
    ('insertText', '\n\nw', 'heading', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw+', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw+\nw+', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw astral', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw astral,format', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw format', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw letter', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw mark', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw nbsp', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw space', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw spaces', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw spaces', 'code', 'end', 'styled', 'edge', ''),
    ('insertText', '\nw tab', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw', 'box', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw', 'bullet', 'end', 'link', 'edge', ''),
    ('insertText', '\nw', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw', 'cell', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw', 'code', 'end', 'styled', 'edge', ''),
    ('insertText', '\nw', 'code', 'start', 'mark', 'edge', ''),
    ('insertText', '\nw', 'empty', 'start', 'edge', 'edge', ''),
    ('insertText', '\nw', 'heading', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw', 'heading', 'end', 'styled', 'edge', ''),
    ('insertText', '\nw', 'ordered', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw', 'para', 'end', 'styled', 'edge', ''),
    ('insertText', '\nw', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', '\nw', 'para', 'inside', 'styled', 'plain', ''),
    ('insertText', '\nw', 'quote', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw+ spaces', 'code', 'end', 'styled', 'edge', ''),
    ('insertText', '\nw+', 'box', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw+', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw+', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw+\n\nw+ tab', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw+\n\nw+\n\nw', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw\n', 'empty', 'start', 'edge', 'edge', ''),
    ('insertText', '\nw\n', 'heading', 'end', 'plain', 'edge', ''),
    ('insertText', '\nw\n', 'heading', 'start', 'edge', 'edge', ''),
    ('insertText', 'w astral', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w astral', 'cell', 'start', 'edge', 'edge', ''),
    ('insertText', 'w astral', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w astral', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w astral,format', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w astral,format', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w astral,format', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w format', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w format', 'code', 'end', 'styled', 'edge', ''),
    ('insertText', 'w format', 'code', 'start', 'edge', 'edge', ''),
    ('insertText', 'w format', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w format', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w letter', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w letter', 'cell', 'start', 'edge', 'edge', ''),
    ('insertText', 'w letter', 'code', 'start', 'edge', 'edge', ''),
    ('insertText', 'w letter', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w letter', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w line break', 'box', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w line break', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w line break', 'bullet', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w line break', 'cell', 'end', 'plain', 'edge', ''),
    ('insertText', 'w line break', 'cell', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w line break', 'code', 'end', 'styled', 'edge', ''),
    ('insertText', 'w line break', 'code', 'inside', 'styled', 'styled', ''),
    ('insertText', 'w line break', 'ordered', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w line break', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w line break', 'para', 'inside', 'link', 'link', ''),
    ('insertText', 'w line break', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w line break', 'para', 'inside', 'styled', 'styled', ''),
    ('insertText', 'w line break', 'para', 'start', 'edge', 'edge', ''),
    ('insertText', 'w line break', 'quote', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w mark', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w mark', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w mark', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w nbsp', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w nbsp', 'cell', 'start', 'edge', 'plain', ''),
    ('insertText', 'w nbsp', 'code', 'end', 'styled', 'edge', ''),
    ('insertText', 'w nbsp', 'code', 'start', 'edge', 'edge', ''),
    ('insertText', 'w nbsp', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w nbsp', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w nbsp', 'para', 'start', 'edge', 'plain', ''),
    ('insertText', 'w nbsp,spaces,tab', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w space', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w space', 'code', 'start', 'edge', 'edge', ''),
    ('insertText', 'w space', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w space', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w spaces', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w spaces', 'bullet', 'start', 'edge', 'plain', ''),
    ('insertText', 'w spaces', 'code', 'end', 'styled', 'edge', ''),
    ('insertText', 'w spaces', 'code', 'start', 'edge', 'edge', ''),
    ('insertText', 'w spaces', 'code', 'start', 'mark', 'edge', ''),
    ('insertText', 'w spaces', 'heading', 'end', 'plain', 'edge', ''),
    ('insertText', 'w spaces', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w spaces', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w spaces', 'para', 'start', 'edge', 'edge', ''),
    ('insertText', 'w spaces', 'quote', 'end', 'plain', 'edge', ''),
    ('insertText', 'w tab', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w tab', 'cell', 'end', 'plain', 'edge', ''),
    ('insertText', 'w tab', 'code', 'start', 'edge', 'edge', ''),
    ('insertText', 'w tab', 'code', 'start', 'mark', 'edge', ''),
    ('insertText', 'w tab', 'heading', 'start', 'edge', 'plain', ''),
    ('insertText', 'w tab', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w tab', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w tab', 'quote', 'start', 'edge', 'plain', ''),
    ('insertText', 'w', 'box', 'end', 'plain', 'edge', ''),
    ('insertText', 'w', 'box', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w', 'box', 'start', 'edge', 'edge', ''),
    ('insertText', 'w', 'box', 'start', 'edge', 'plain', ''),
    ('insertText', 'w', 'bullet', 'end', 'link', 'edge', ''),
    ('insertText', 'w', 'bullet', 'end', 'plain', 'edge', ''),
    ('insertText', 'w', 'bullet', 'inside', 'link', 'link', ''),
    ('insertText', 'w', 'bullet', 'inside', 'plain', 'link', ''),
    ('insertText', 'w', 'bullet', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w', 'bullet', 'inside', 'plain', 'styled', ''),
    ('insertText', 'w', 'bullet', 'inside', 'styled', 'plain', ''),
    ('insertText', 'w', 'bullet', 'start', 'edge', 'edge', ''),
    ('insertText', 'w', 'bullet', 'start', 'edge', 'link', ''),
    ('insertText', 'w', 'bullet', 'start', 'edge', 'plain', ''),
    ('insertText', 'w', 'cell', 'end', 'link', 'edge', ''),
    ('insertText', 'w', 'cell', 'end', 'plain', 'edge', ''),
    ('insertText', 'w', 'cell', 'end', 'styled', 'edge', ''),
    ('insertText', 'w', 'cell', 'inside', 'plain', 'link', ''),
    ('insertText', 'w', 'cell', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w', 'cell', 'inside', 'plain', 'styled', ''),
    ('insertText', 'w', 'cell', 'inside', 'styled', 'plain', ''),
    ('insertText', 'w', 'cell', 'start', 'edge', 'edge', ''),
    ('insertText', 'w', 'cell', 'start', 'edge', 'link', ''),
    ('insertText', 'w', 'cell', 'start', 'edge', 'plain', ''),
    ('insertText', 'w', 'closing shared HEADING_2', 'end', 'plain', 'edge', ''),
    ('insertText', 'w', 'code', 'end', 'styled', 'edge', ''),
    ('insertText', 'w', 'code', 'inside', 'styled', 'styled', ''),
    ('insertText', 'w', 'code', 'start', 'edge', 'edge', ''),
    ('insertText', 'w', 'code', 'start', 'edge', 'styled', ''),
    ('insertText', 'w', 'code', 'start', 'mark', 'edge', ''),
    ('insertText', 'w', 'code', 'start', 'mark', 'styled', ''),
    ('insertText', 'w', 'heading', 'end', 'plain', 'edge', ''),
    ('insertText', 'w', 'heading', 'end', 'styled', 'edge', ''),
    ('insertText', 'w', 'heading', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w', 'heading', 'inside', 'styled', 'styled', ''),
    ('insertText', 'w', 'heading', 'start', 'edge', 'edge', ''),
    ('insertText', 'w', 'heading', 'start', 'edge', 'plain', ''),
    ('insertText', 'w', 'heading', 'start', 'edge', 'styled', ''),
    ('insertText', 'w', 'ordered', 'end', 'plain', 'edge', ''),
    ('insertText', 'w', 'ordered', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w', 'ordered', 'start', 'edge', 'plain', ''),
    ('insertText', 'w', 'para', 'end', 'link', 'edge', ''),
    ('insertText', 'w', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w', 'para', 'inside', 'link', 'link', ''),
    ('insertText', 'w', 'para', 'inside', 'link', 'plain', ''),
    ('insertText', 'w', 'para', 'inside', 'plain', 'link', ''),
    ('insertText', 'w', 'para', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w', 'para', 'inside', 'plain', 'styled', ''),
    ('insertText', 'w', 'para', 'inside', 'styled', 'styled', ''),
    ('insertText', 'w', 'para', 'start', 'edge', 'edge', ''),
    ('insertText', 'w', 'para', 'start', 'edge', 'link', ''),
    ('insertText', 'w', 'para', 'start', 'edge', 'plain', ''),
    ('insertText', 'w', 'para', 'start', 'edge', 'styled', ''),
    ('insertText', 'w', 'quote', 'end', 'plain', 'edge', ''),
    ('insertText', 'w', 'quote', 'inside', 'plain', 'plain', ''),
    ('insertText', 'w', 'quote', 'start', 'edge', 'plain', ''),
    ('insertText', 'w\n spaces', 'para', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\n', 'box', 'start', 'edge', 'plain', ''),
    ('insertText', 'w\n', 'empty', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\n', 'heading', 'start', 'edge', 'plain', ''),
    ('insertText', 'w\n', 'ordered', 'start', 'edge', 'plain', ''),
    ('insertText', 'w\n', 'para', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\n', 'para', 'start', 'edge', 'plain', ''),
    ('insertText', 'w\n', 'quote', 'start', 'edge', 'plain', ''),
    ('insertText', 'w\n\n', 'heading', 'start', 'edge', 'plain', ''),
    ('insertText', 'w\n\n', 'para', 'start', 'edge', 'plain', ''),
    ('insertText', 'w\n\nw', 'para', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\n\nw+', 'para', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw', 'box', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw', 'bullet', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw', 'heading', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw', 'ordered', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw+', 'box', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw+', 'bullet', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw\n', 'heading', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw\n\nw', 'para', 'start', 'edge', 'edge', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'code', 'text', 'code', 'edge', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'code', 'text', 'empty', 'code', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'empty', 'paras', 'para', 'empty', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'empty', 'text', 'edge', 'cell', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'empty', 'text', 'edge', 'code', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'empty', 'text', 'edge', 'edge', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'empty', 'text', 'para', 'code', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'empty', 'text', 'para', 'edge', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'heading', 'paras', 'para', 'empty', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'heading', 'paras', 'para', 'para', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'heading', 'text', 'heading', 'heading', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'heading', 'text', 'heading', 'para', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'heading', 'text', 'para', 'para', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'paras', 'edge', 'empty', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'paras', 'edge', 'para', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'paras', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'paras', 'heading', 'ordered', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'paras', 'heading', 'para', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'paras', 'para', 'para', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'text', 'code', 'edge', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'text', 'code', 'empty', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'text', 'edge', 'edge', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'text', 'edge', 'empty', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'text', 'empty', 'bullet', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'text', 'empty', 'edge', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'text', 'heading', 'edge', ''),
    ('updateParagraphStyle', 'fields indentStart', 'para', 'text', 'edge', 'empty', ''),
    ('updateParagraphStyle', 'fields indentStart', 'para', 'text', 'edge', 'heading', ''),
    ('updateParagraphStyle', 'fields indentStart', 'para', 'text', 'heading', 'empty', ''),
    ('updateParagraphStyle', 'heading', 'heading', 'text', 'code', 'edge', ''),
    ('updateParagraphStyle', 'heading', 'heading', 'text', 'heading', 'edge', ''),
    ('updateParagraphStyle', 'heading', 'heading', 'text', 'heading', 'heading', ''),
    ('updateParagraphStyle', 'heading', 'heading', 'text', 'heading', 'para', ''),
    ('updateParagraphStyle', 'heading', 'heading', 'text', 'para', 'heading', ''),
    ('updateParagraphStyle', 'heading', 'heading', 'text', 'para', 'para', ''),
    ('updateParagraphStyle', 'heading', 'para', 'text', 'code', 'edge', ''),
    ('updateParagraphStyle', 'heading', 'para', 'text', 'edge', 'empty', ''),
    ('updateParagraphStyle', 'heading', 'para', 'text', 'edge', 'heading', ''),
    ('updateParagraphStyle', 'heading', 'para', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'heading', 'para', 'text', 'empty', 'para', ''),
    ('updateParagraphStyle', 'heading', 'para', 'text', 'heading', 'edge', ''),
    ('updateParagraphStyle', 'heading', 'para', 'text', 'heading', 'empty', ''),
    ('updateParagraphStyle', 'heading', 'para', 'text', 'para', 'empty', ''),
    ('updateParagraphStyle', 'heading', 'para', 'text', 'para', 'para', ''),
    ('updateParagraphStyle', 'normal', 'box', 'text', 'box', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'box', 'text', 'empty', 'box', ''),
    ('updateParagraphStyle', 'normal', 'bullet', 'text', 'bullet', 'bullet', ''),
    ('updateParagraphStyle', 'normal', 'bullet', 'text', 'bullet', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'bullet', 'text', 'code', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'bullet', 'text', 'empty', 'bullet', ''),
    ('updateParagraphStyle', 'normal', 'code', 'text', 'code', 'code', ''),
    ('updateParagraphStyle', 'normal', 'code', 'text', 'code', 'edge', ''),
    ('updateParagraphStyle', 'normal', 'empty', 'text', 'edge', 'cell', ''),
    ('updateParagraphStyle', 'normal', 'empty', 'text', 'edge', 'code', ''),
    ('updateParagraphStyle', 'normal', 'empty', 'text', 'edge', 'edge', ''),
    ('updateParagraphStyle', 'normal', 'empty', 'text', 'para', 'code', ''),
    ('updateParagraphStyle', 'normal', 'empty', 'text', 'para', 'edge', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'paras', 'edge', 'heading', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'paras', 'heading', 'heading', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'part', 'edge', 'para', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'part', 'para', 'para', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'text', 'heading', 'edge', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'text', 'heading', 'heading', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'text', 'heading', 'para', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'text', 'para', 'cell', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'text', 'para', 'heading', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'text', 'para', 'ordered', ''),
    ('updateParagraphStyle', 'normal', 'heading', 'text', 'para', 'para', ''),
    ('updateParagraphStyle', 'normal', 'ordered', 'text', 'empty', 'ordered', ''),
    ('updateParagraphStyle', 'normal', 'ordered', 'text', 'ordered', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'code', 'edge', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'edge', 'edge', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'empty', 'edge', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'heading', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'para', 'empty', ''),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'box', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'code', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'heading', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'para', 'paras', 'edge', 'edge', 'styled'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'box', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'cell', 'part', 'edge', 'plain', 'styled'),
    ('updateTextStyle', 'bold off', 'cell', 'part', 'styled', 'edge', 'styled'),
    ('updateTextStyle', 'bold off', 'cell', 'part', 'styled', 'plain', 'styled'),
    ('updateTextStyle', 'bold off', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'cell', 'text', 'edge', 'edge', 'styled'),
    ('updateTextStyle', 'bold off', 'code', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'heading', 'text', 'edge', 'edge', 'styled'),
    ('updateTextStyle', 'bold off', 'para', 'part', 'plain', 'plain', 'styled'),
    ('updateTextStyle', 'bold off', 'para', 'part', 'plain', 'styled', 'plain'),
    ('updateTextStyle', 'bold off', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold on', 'box', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'box', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'bullet', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'bullet', 'part', 'link', 'link', 'link'),
    ('updateTextStyle', 'bold on', 'bullet', 'part', 'link', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'bullet', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'bold on', 'bullet', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'bullet', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'cell', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'cell', 'part', 'link', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'cell', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'bold on', 'cell', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'cell', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold on', 'code', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'bold on', 'code', 'part', 'mark', 'styled', 'styled'),
    ('updateTextStyle', 'bold on', 'code', 'part', 'styled', 'styled', 'styled'),
    ('updateTextStyle', 'bold on', 'heading', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'heading', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'bold on', 'heading', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold on', 'ordered', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'para', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'para', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'bold on', 'para', 'part', 'link', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'para', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'bold on', 'para', 'part', 'plain', 'link', 'link'),
    ('updateTextStyle', 'bold on', 'para', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'para', 'part', 'plain', 'plain', 'styled'),
    ('updateTextStyle', 'bold on', 'para', 'part', 'plain', 'styled', 'styled'),
    ('updateTextStyle', 'bold on', 'para', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'quote', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'bold on', 'quote', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'edge', 'styled', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'link', 'edge', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'link', 'styled', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'styled', 'edge', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'styled', 'link', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'styled', 'styled', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'para', 'part', 'link', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'para', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor off', 'para', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'box', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'box', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'bullet', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'bullet', 'part', 'link', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'bullet', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'bullet', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'bullet', 'part', 'plain', 'styled', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'bullet', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'cell', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'cell', 'part', 'link', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'cell', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'cell', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'cell', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'code', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'foregroundColor on', 'code', 'part', 'mark', 'styled', 'styled'),
    ('updateTextStyle', 'foregroundColor on', 'heading', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'heading', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'ordered', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'ordered', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'para', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'para', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'foregroundColor on', 'para', 'part', 'link', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'para', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'para', 'part', 'plain', 'link', 'link'),
    ('updateTextStyle', 'foregroundColor on', 'para', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'para', 'part', 'plain', 'styled', 'styled'),
    ('updateTextStyle', 'foregroundColor on', 'para', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'quote', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'foregroundColor on', 'quote', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'italic off', 'box', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'code', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'heading', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'para', 'part', 'plain', 'plain', 'styled'),
    ('updateTextStyle', 'italic off', 'para', 'part', 'plain', 'styled', 'plain'),
    ('updateTextStyle', 'italic off', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic on', 'box', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'italic on', 'bullet', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'italic on', 'cell', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'italic on', 'cell', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'italic on', 'cell', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'italic on', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic on', 'code', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'italic on', 'code', 'part', 'mark', 'styled', 'styled'),
    ('updateTextStyle', 'italic on', 'heading', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'italic on', 'ordered', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'italic on', 'para', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'italic on', 'para', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'italic on', 'para', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'italic on', 'para', 'part', 'plain', 'link', 'link'),
    ('updateTextStyle', 'italic on', 'para', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'italic on', 'para', 'part', 'plain', 'styled', 'styled'),
    ('updateTextStyle', 'italic on', 'quote', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'italic on', 'quote', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'link off', 'box', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'code', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'heading', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'para', 'part', 'plain', 'link', 'link'),
    ('updateTextStyle', 'link off', 'para', 'part', 'plain', 'plain', 'link'),
    ('updateTextStyle', 'link off', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link on', 'box', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'box', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'bullet', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'bullet', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'link on', 'bullet', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'bullet', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'cell', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'cell', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'link on', 'cell', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'cell', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link on', 'code', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'link on', 'code', 'part', 'mark', 'styled', 'styled'),
    ('updateTextStyle', 'link on', 'heading', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'ordered', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'ordered', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'para', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'para', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'link on', 'para', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'link on', 'para', 'part', 'plain', 'plain', 'link'),
    ('updateTextStyle', 'link on', 'para', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'para', 'part', 'plain', 'styled', 'styled'),
    ('updateTextStyle', 'link on', 'para', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'quote', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'link on', 'quote', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'box', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'code', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'heading', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'para', 'part', 'plain', 'plain', 'styled'),
    ('updateTextStyle', 'strikethrough off', 'para', 'part', 'plain', 'styled', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'box', 'paras', 'edge', 'edge', 'styled'),
    ('updateTextStyle', 'strikethrough on', 'box', 'paras', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'box', 'paras', 'edge', 'plain', 'styled'),
    ('updateTextStyle', 'strikethrough on', 'box', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'box', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'bullet', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'cell', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'cell', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'cell', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'code', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'strikethrough on', 'code', 'part', 'mark', 'styled', 'styled'),
    ('updateTextStyle', 'strikethrough on', 'heading', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'heading', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'ordered', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'para', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'para', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'strikethrough on', 'para', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'para', 'part', 'plain', 'link', 'link'),
    ('updateTextStyle', 'strikethrough on', 'para', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'para', 'part', 'plain', 'plain', 'styled'),
    ('updateTextStyle', 'strikethrough on', 'para', 'part', 'plain', 'styled', 'styled'),
    ('updateTextStyle', 'strikethrough on', 'para', 'part', 'styled', 'styled', 'styled'),
    ('updateTextStyle', 'strikethrough on', 'quote', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough on', 'quote', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'box', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'bullet', 'part', 'styled', 'plain', 'styled'),
    ('updateTextStyle', 'weightedFontFamily off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'styled', 'edge', 'styled'),
    ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'styled', 'plain', 'styled'),
    ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'styled', 'styled', 'styled'),
    ('updateTextStyle', 'weightedFontFamily off', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'code', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'heading', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'para', 'part', 'link', 'plain', 'styled'),
    ('updateTextStyle', 'weightedFontFamily off', 'para', 'part', 'plain', 'plain', 'styled'),
    ('updateTextStyle', 'weightedFontFamily off', 'para', 'part', 'plain', 'styled', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'para', 'part', 'styled', 'plain', 'styled'),
    ('updateTextStyle', 'weightedFontFamily off', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'box', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'box', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'bullet', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'bullet', 'part', 'link', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'bullet', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'bullet', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'bullet', 'part', 'plain', 'styled', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'bullet', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'link', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'edge', 'styled'),
    ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'plain', 'styled'),
    ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'cell', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'code', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'weightedFontFamily on', 'code', 'part', 'mark', 'styled', 'styled'),
    ('updateTextStyle', 'weightedFontFamily on', 'ordered', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'ordered', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'para', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'para', 'part', 'edge', 'styled', 'styled'),
    ('updateTextStyle', 'weightedFontFamily on', 'para', 'part', 'link', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'para', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'para', 'part', 'plain', 'link', 'link'),
    ('updateTextStyle', 'weightedFontFamily on', 'para', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'para', 'part', 'plain', 'styled', 'styled'),
    ('updateTextStyle', 'weightedFontFamily on', 'para', 'part', 'styled', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'quote', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'quote', 'part', 'plain', 'plain', 'plain'),
})
STYLE_FIELDS = {"strong": ("bold", True), "em": ("italic", True), "s": ("strikethrough", True),
                "code": ("weightedFontFamily", {"fontFamily": "Roboto Mono"})}


class Whole(Exception):
    """A change the writer does not write in place: `key` of WHOLE and what it names; since PD-006 its block's
    rewrite or a refusal (`plan_blocks`), but `replace`, the whole replace."""

    def __init__(self, key: str, what: str = ""):
        super().__init__(WHOLE[key].format(what))
        self.key, self.what = key, what


class Stale(Exception):
    """Google refused a batch as planned on a revision the Doc no longer has (PD-005, R1, the retry rule)."""


def stale_revision(status, message: str) -> bool:
    """Whether Google's refusal is of a stale revision: HTTP 400 with the reason the pilot recorded for it, "The
    required revision ID '...' does not match the latest revision." (pilot 8, both cases, both runs); any other
    refusal is not begun again."""
    return status == 400 and "does not match the latest revision" in message


def _doc_paras(content: list, lists: dict, out: list, cell: tuple | None = None) -> None:
    """Every paragraph of a body or of a table's cells: its indexes, its characters with their styles, its kind."""
    for el in content:
        if "table" in el:
            for r, row in enumerate(el["table"].get("tableRows", [])):
                for c, tc in enumerate(row.get("tableCells", [])):
                    _doc_paras(tc.get("content", []), lists, out, (el["startIndex"], r, c))
            continue
        if "paragraph" not in el:
            continue
        p = el["paragraph"]
        chars, objects, raw = [], [], []
        for e in p.get("elements", []):
            if "textRun" in e:
                ts = e["textRun"].get("textStyle", {})
                styles = _styles_of(ts)
                link = (ts.get("link") or {}).get("url")
                for u in _units16(e["textRun"].get("content", "")):
                    chars.append((u, styles, link))
                    raw.append(ts)
            else:
                name = next((k for k in e if k not in ("startIndex", "endIndex")), "")
                objects.append(name)
                chars.append(("￼", frozenset(), None))
                raw.append({})
        style = p.get("paragraphStyle", {})
        named = style.get("namedStyleType", "NORMAL_TEXT")
        bullet = p.get("bullet")
        kind = ""
        if bullet:
            levels = lists.get(bullet["listId"], {}).get("listProperties", {}).get("nestingLevels", [{}])
            glyph = levels[min(bullet.get("nestingLevel", 0), len(levels) - 1)] if levels else {}
            kind = "bullet" if glyph.get("glyphSymbol") else "box" \
                if glyph.get("glyphType", "GLYPH_TYPE_UNSPECIFIED") == "GLYPH_TYPE_UNSPECIFIED" else "ordered"
        out.append({"start": el["startIndex"], "end": el["endIndex"], "chars": chars[:-1] if chars else [],
                    "named": named, "list": kind, "level": bullet.get("nestingLevel", 0) if bullet else 0,
                    "quote": bool((style.get("indentEnd") or {}).get("magnitude")), "objects": objects,
                    "cell": cell, "raw": raw[:-1], "newline": raw[-1] if raw else {},
                    "style": style, "bullet": bullet})  # every field, as read


def _styles_of(ts: dict) -> frozenset:
    """The styles of a reading (STYLE_FIELDS) that a text style holds."""
    return frozenset(n for n, (f, v) in STYLE_FIELDS.items()
                     if ((ts.get(f) or {}).get("fontFamily") == _MONO["fontFamily"]
                         if f == "weightedFontFamily" else ts.get(f) is True))


# A table cell's own style as Google's import gives every cell of a markdown table (4,858 recorded cells)
CELL_STYLE = {"contentAlignment": "TOP", "rowSpan": 1, "columnSpan": 1, **{
    f"padding{side}": {"magnitude": 5, "unit": "PT"} for side in ("Top", "Bottom", "Left", "Right")}}


# A table cell's paragraph style as Google's `insertTable` gives every cell it makes, beyond the import's: the live
# run's E2 `table made`, both runs (tests/roundtrip/live/README.md, "E2 tables, quotes and a hard break")
MADE_CELL_PARAGRAPH = {"lineSpacing": 100, "spacingMode": "COLLAPSE_LISTS"}


def _row_looks(doc: dict) -> dict:
    """For each row of the Doc's tables, by (its table's start, its index): what the row, its cells and their
    paragraphs hold beyond a plain row of Google's import or of its `insertTable`, each field as (its name, its value
    as JSON), so that two rows with one field of other values differ; and the fields, by name, that its text holds.
    Both are empty for such a row, the one kind a row was measured put in below (TB-001, TB-558 raw D36; the live
    run's W5). `_names` gives the first by name."""
    paras: list[dict] = []
    content = doc.get("body", {}).get("content", [])
    _doc_paras(content, doc.get("lists", {}), paras)
    out: dict = {}

    def said(k, v) -> tuple:
        return k, json.dumps(v, sort_keys=True)
    for el in content:
        for r, row in enumerate(el.get("table", {}).get("tableRows", [])):
            own = {said(k, v) for k, v in (row.get("tableRowStyle") or {}).items() if _says_something(v)}
            for c, tc in enumerate(row.get("tableCells", [])):
                own |= {said(f"{k} {c}", v) for k, v in (tc.get("tableCellStyle") or {}).items()
                        if v != CELL_STYLE.get(k) and (v if k == "backgroundColor" else _says_something(v))}
                # (a black background is {"color": {"rgbColor": {}}}); and a cell of two paragraphs or more
                own |= {said("paragraphs", c)} if len(tc.get("content", [])) > 1 else set()
            out[el["startIndex"], r] = (own, set())
    for p in paras:
        if p["cell"] is not None:
            own, text = out[p["cell"][:2]]
            c = p["cell"][2]
            own.update(said(f"{k} {c}", p["style"][k]) for k in _paragraph_by_hand(p)
                       if MADE_CELL_PARAGRAPH.get(k, ()) != p["style"][k])
            own.update(said(f"{k} {c}", v) for k, v in (("bullet", p["bullet"]), ("objects", sorted(p["objects"])),
                                                       ("namedStyleType", p["named"] != "NORMAL_TEXT" and p["named"]))
                       if v)
            text.update(k for ts in (*p["raw"], p["newline"]) for k, v in ts.items() if v)
    return out


def _names(own: set) -> set:
    """The fields of a row's look (`_row_looks`) by name alone, a cell's number left out."""
    return {k.split(" ")[0] for k, _ in own}


def _units16(text: str) -> list[str]:
    b = text.encode("utf-16-le", "surrogatepass")
    return [chr(int.from_bytes(b[k:k + 2], "little")) for k in range(0, len(b), 2)]


def _plain(chars) -> str:
    return "".join(c[0] for c in chars).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _group(p: dict) -> str:
    """How a paragraph joins its neighbours in the export: `text` and `list` paragraphs side by side read as one
    paragraph or one list; an empty paragraph keeps them apart; a heading, a rule and code stand alone."""
    text = _plain(p["chars"])
    if p["cell"] is not None or text.startswith(CODE_MARK) or "horizontalRule" in p["objects"] or \
            p["named"] != "NORMAL_TEXT":
        return "own"
    return "list" if p["list"] else "text" if text else "empty"


def _beside(doc: dict, start: int, end: int, past_empty: bool = False) -> tuple[str, str]:
    """The groups of the body's paragraphs right before `start` and right at `end`, "" at the body's ends; with
    `past_empty`, of the nearest ones that are not empty."""
    paras: list[dict] = []
    _doc_paras(doc.get("body", {}).get("content", []), doc.get("lists", {}), paras)
    body = [p for p in paras if p["cell"] is None]
    k = next((n for n, p in enumerate(body) if p["end"] == start), None)
    j = next((n for n, p in enumerate(body) if p["start"] == end), None)
    while past_empty and k is not None and k >= 0 and _group(body[k]) == "empty":
        k -= 1
    while past_empty and j is not None and j < len(body) and _group(body[j]) == "empty":
        j += 1
    before = _group(body[k]) if k is not None and k >= 0 else ""
    after = _group(body[j]) if j is not None and j < len(body) else ""
    return before, after


def doc_units(doc: dict) -> list[dict]:
    """The Doc's units as its `documents.get` holds them, in the order its export writes them: a code block, the
    paragraphs between two marks U+E907; a table row, its cells; a paragraph or more side by side with no empty one
    between them, one unit, as the export joins them by a hard break; a list item; a heading, also one that shares a
    code block's closing mark's paragraph, from the index after the mark; a rule. An empty paragraph is none."""
    paras: list[dict] = []
    _doc_paras(doc.get("body", {}).get("content", []), doc.get("lists", {}), paras)
    out, k = [], 0
    while k < len(paras):
        p = paras[k]
        text = _plain(p["chars"])
        if p["cell"] is not None:
            row = [q for q in paras[k:] if q["cell"] is not None and q["cell"][:2] == p["cell"][:2]]
            out.append({"kind": "row", "paras": row})
            k += len(row)
            continue
        if text.startswith(CODE_MARK):
            j = k + 1
            if CODE_MARK not in text[1:]:
                while j < len(paras) and not _plain(paras[j]["chars"]).startswith(CODE_MARK):
                    j += 1
                j += 1
            out.append({"kind": "code", "paras": paras[k:j]})
            closing = paras[j - 1] if k < j - 1 < len(paras) else None
            if closing is not None and len(closing["chars"]) > 1:  # Google's import puts a heading right after a
                # code block in the closing mark's paragraph (CB-351, CB-358, HD-551, TX-580): its words are a unit
                # of their own, one index past the mark, the mark left to the code block (`mark`)
                rest = {**closing, "start": closing["start"] + 1, "chars": closing["chars"][1:],
                        "raw": closing["raw"][1:], "mark": True}
                named = closing["named"]
                out.append({"kind": "heading" if named.startswith("HEADING_") or named == "TITLE" else "para",
                            "paras": [rest]})
            k = j
            continue
        if not text.strip(" ") and p["named"] == "NORMAL_TEXT" and not p["list"] and not p["objects"]:
            k += 1  # a paragraph of spaces alone too: the export's line of them is a blank line (PA-569)
            continue
        if "horizontalRule" in p["objects"]:
            out.append({"kind": "rule", "paras": [p]})
        elif p["named"].startswith("HEADING_") or p["named"] == "TITLE":
            out.append({"kind": "heading", "paras": [p]})
        elif p["list"]:
            out.append({"kind": "item", "paras": [p]})
        else:
            j = k + 1
            while j < len(paras) and paras[j]["cell"] is None and paras[j]["named"] == "NORMAL_TEXT" and \
                    not paras[j]["list"] and _plain(paras[j]["chars"]) and \
                    not _plain(paras[j]["chars"]).startswith(CODE_MARK) and "horizontalRule" not in paras[j]["objects"]:
                j += 1
            out.append({"kind": "para", "paras": paras[k:j]})
            k = j
            continue
        k += 1
    seen = []  # the footnotes' texts, which the export writes last, as definitions, in the order of their marks
    for el in _body_elements(doc.get("body", {}).get("content", [])):
        for e in el.get("paragraph", {}).get("elements", []):
            fid = (e.get("footnoteReference") or {}).get("footnoteId")
            if fid and fid not in seen:
                seen.append(fid)
    for fid in seen:
        notes: list[dict] = []
        _doc_paras([{**el, "startIndex": el.get("startIndex", 0)} for el in
                    (doc.get("footnotes", {}).get(fid) or {}).get("content", [])], doc.get("lists", {}), notes)
        out += [{"kind": "para", "paras": [{**q, "footnote": fid}]} for q in notes]
    return out


def _body_elements(content: list):
    """The body's structural elements in order, those of a table's cells in their place."""
    for el in content:
        if "table" in el:
            for row in el["table"].get("tableRows", []):
                for tc in row.get("tableCells", []):
                    yield from _body_elements(tc.get("content", []))
        else:
            yield el


def _squash(text: str) -> str:
    return " ".join(text.replace("\x0b", " ").split())


def _doc_text(du: dict) -> str:
    if du["kind"] == "code":
        lines = [_plain(p["chars"]) for p in du["paras"]]
        lines[0] = lines[0][1:]
        return "\n".join(x for x in lines if not x.startswith(CODE_MARK))
    if du["kind"] == "row":
        return "".join(_squash(_plain(p["chars"])) + "|" for p in du["paras"])
    return " ".join(_plain(p["chars"]).replace("\ufffc", "") if p["objects"] else _plain(p["chars"])
                    for p in du["paras"])  # a rule, a footnote's mark; U+FFFC typed as text stays (TX-566)


def _export_text(u: dict) -> str:
    if u["kind"][0] == "code":
        return "\n".join(t[0] for t in u["tokens"])
    return re.sub(r"\[\^\w+\]", "", re.sub(r"^\[\^\w+\]:[ \t]*", "", "".join(t[0] for t in u["tokens"])))


def place_units(doc: dict, export: str) -> tuple[list, list]:
    """The export's units and, for each, the Doc's unit that holds it; raises Whole("mapping") where the two do not
    read alike unit for unit."""
    E = units(export)[0]
    D = doc_units(doc)
    if len(E) != len(D):
        raise Whole("mapping", f"{len(E)} units in the export, {len(D)} in the Doc")
    for e, du in zip(E, D):
        kind = e["kind"][0]
        if kind == "html" or kind == "front":
            raise Whole("mapping", "an HTML block or front matter in the Doc")
        want = {"para": "para", "heading": "heading", "item": "item", "code": "code", "row": "row", "rule": "rule"}
        if want.get(kind) != du["kind"]:
            raise Whole("mapping", f"a {kind} against a {du['kind']}")
        a, b = _export_text(e), _doc_text(du)
        if kind == "code" and a != b or kind != "code" and _squash(a) != _squash(b):
            raise Whole("mapping", f"{_squash(a)[:40]!r}")
    return E, D


def _literals_placed(E: list, D: list, R: list) -> tuple[list, list]:
    """The export's units and the Doc's with the tool's literal form of a block read as the paragraph and the block
    the file `R` holds (`_literal_at`): the Doc's unit, one paragraph a line, cut in two, the paragraph's and the
    block's, kind `literal`, each marked as its export unit is. The writer writes them only as the live
    run measured it (`_literal_words`, `_beside_literal`, `_literal_untouched`)."""
    lit = _literal_at(R, E)
    E2, D2 = [], []
    for e, (u, du) in enumerate(zip(E, D)):
        ps = du["paras"]
        if e not in lit or len(ps) != len(u["src"]) or any("\x0b" in _plain(p["chars"]) or p["objects"] for p in ps) \
                or [_plain(p["chars"]) for p in ps[1:]] != lit[e][1]["src"]:
            E2.append(u)
            D2.append(du)
            continue
        E2 += [dict(lit[e][0], literal="joined"), dict(lit[e][1], literal="block")]
        D2 += [{"kind": "para", "paras": ps[:1], "literal": "joined"},
               {"kind": "literal", "paras": ps[1:], "literal": "block"}]
    return E2, D2


def _literal_untouched(du: dict | None, what: str) -> None:
    """A block in the tool's literal form, or the paragraph it is joined to, is written only as the live run's E4
    wrote it (`_literal_words`, `_beside_literal`): a word changed in either, a paragraph put in or deleted beside the
    two. Anything else there, a unit put in between them, either deleted, a line added, is not measured (hole W6)."""
    if du is not None and du.get("literal"):
        raise Whole("W6", f"{what} a block in its literal form or the paragraph it is joined to")


def _literal_words(plan: _Plan, k: int, du: dict, b: dict, a: dict) -> None:
    """Words changed in a block's literal form, or in the paragraph it is joined to (the live run's E4 `word in its
    line` and `word in its paragraph`, both runs: one word each, by `deleteContentRange` and `insertText`): in a code
    block with its fences, its language and its count of lines as they were, each line changed by its own words; in
    the paragraph, plain words with no style or link, one line still. `_rewrite` writes each, `proven` holds its
    requests, and the closing check reads the literal as the file's block again (`read_literals`)."""
    plan.literal = True
    def no(why: str):
        raise Whole("W6", f"{why} in a block in its literal form or the paragraph it is joined to")

    if du["literal"] == "joined":
        words = _chars_of(_with_runs(a, _runs(a)), False) if BREAK not in texts(reading(a)[1]) else []
        if a["kind"] != ("para", "", "", 0, 0) or not words or any(c[1] or c[2] for c in [*words, *du["paras"][0][
                "chars"]]) or re.search(r"[\t\xa0]|  ", _plain(words)):
            no("a change of more than plain words")
        lines, paras = [words], du["paras"]
        plan.edits[k] = (reading(a), plan.held[k])
    else:
        was, now = literal_lines(b), literal_lines(a)
        if b["kind"][0] != "code" or a["kind"][0] != "code" or was is None or now is None or len(was) != len(now) or \
                (was[0], was[-1]) != (now[0], now[-1]) or [_plain(p["chars"]) for p in du["paras"]] != was:
            no("a change of more than words in a code line")
        lines, paras = [[(u, frozenset(), None) for u in _units16(x)] for x in now], du["paras"]
        plan.edits[k] = (reading(a), plan.held[k])
    for p, words in reversed([*zip(paras, lines)]):
        if not words:
            no("a line emptied")
        if [c[0] for c in p["chars"]] != [c[0] for c in words]:
            if any(c[1] or c[2] for c in p["chars"]):
                no("words with a style")
            plan.add(p["start"], _rewrite(p, words, False))


def _beside_literal(plan: _Plan, k: int, du: dict) -> None:
    """A plain paragraph right before a literal's paragraph, or right after a literal, deleted with its break and the
    empty paragraph after it (the live run's E4 `units beside it deleted`, both runs)."""
    plan.literal = True
    body = _body_paras(plan.doc)
    p = du["paras"][0]
    n = next((n for n, q in enumerate(body) if q["start"] == p["start"]), None)
    if du["kind"] != "para" or du.get("literal") or len(du["paras"]) != 1 or p["quote"] or p["objects"] or \
            n is None or n == 0 or n + 2 >= len(body) or body[n - 1]["chars"] or body[n + 1]["chars"] or \
            not body[n + 2]["chars"]:
        raise Whole("W6", "the unit beside a block in its literal form deleted, which was measured of a plain "
                          "paragraph between two empty ones alone")
    plan.edits[k] = None
    plan.add(p["start"], [{"deleteContentRange": {"range": {"startIndex": p["start"],
                                                            "endIndex": body[n + 1]["end"]}}}])


def reading(u: dict) -> tuple:
    """A unit's reading as the closing check compares it: kind, state and tokens, the tool's literal tick read as
    the state it stands for, an HTML block as the paragraph the Doc holds of it, and no info string."""
    kind, tokens = u["kind"], list(u["tokens"])
    if kind[0] == "html":
        kind = ("para", "", "", kind[3], kind[4])
    said = u.get("said")
    if said and kind[0] == "item" and kind[2] == "open":
        k = 0
        while k < len(tokens) and tokens[k][0] != "]":
            k += 1
        tokens = tokens[k + 1:]
        while tokens and tokens[0][0] == " ":
            tokens = tokens[1:]
        kind = kind[:2] + (STATES[said],) + kind[3:]
    return kind, tuple((x, st, doc_target(link)) for x, st, link in tokens)  # a link as the gdoc holds it, so the
    # export's `http://docs/setup.md` and `../x.md` read as the md's `docs/setup.md` and `../x.md`


def _skeleton(doc: dict) -> list[dict]:
    """The Doc's paragraphs as `request_shapes` reads them: where each starts, its kind, and a class per UTF-16 unit
    of its text: `plain`, `styled`, `link`, or `mark` (a code block's mark U+E907, an element that is no text)."""
    paras: list[dict] = []
    _doc_paras(doc.get("body", {}).get("content", []), doc.get("lists", {}), paras)
    out, code = [], False
    looks = _row_looks(doc) if any(p["cell"] for p in paras) else {}
    for p in paras:
        text = _plain(p["chars"])
        opens = text.startswith(CODE_MARK) and not code
        kind = "cell" if p["cell"] is not None else "code" if code or opens else \
            "heading" if p["named"] != "NORMAL_TEXT" else p["list"] or ("quote" if p["quote"] else
                                                                       "para" if p["chars"] else "empty")
        if code and text.startswith(CODE_MARK) and len(text) > 1:  # a heading in the closing mark's paragraph
            kind = f"closing shared {p['named']}"  # (CB-351): a context of its own, by its named style, proven
            # only where the live run's M2 wrote (a HEADING_2)
        if text.startswith(CODE_MARK) and (code or CODE_MARK not in text[1:]):
            code = not code
        cls = ["mark" if c[0] in (CODE_MARK, "￼") else "link" if c[2] else "styled" if c[1] else "plain"
               for c in p["chars"]]
        out.append({"start": p["start"], "kind": kind, "chars": cls,
                    "label": p["cell"] is None and text.startswith((FOOTER_LABEL, FOOTER_LABEL_OLD)),
                    "cell": p["cell"],
                    "look": _names(looks[p["cell"][:2]][0]) | looks[p["cell"][:2]][1] if p["cell"] else ()})
    return out


# The punctuation and symbols the recorded inserts hold, every insertText of the record's raw layer and of the
# write-side pilot: with ASCII letters and digits, single spaces and newlines, the characters an insert's shape does
# not name (`_insert_classes`); and those of the live run's inserts the model gives as Google did (D1 (c) and (d):
# `, ; : ! ? ' " ( ) /`, `€` and `©`; stage 4's B1, `&` and `\` in AL-001 F29's new paragraph and `~` in EM-521 F01's,
# both runs; the fourth live run's G1 and H3, md2gdoc's syncs of excerpts of real files, both runs: `@`, `±`, `–`, `“`
# and `”`). tests/test_docmodel.py derives it from both again (`insert_punctuation`) and holds it equal.
INSERT_PUNCTUATION = frozenset('!"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~©±–“”€')


def _insert_classes(t: str) -> str:
    """The classes of character an insert holds beyond ASCII letters and digits, single spaces, newlines and
    INSERT_PUNCTUATION, by name, each once: `tab`, `nbsp`, `spaces` (two or more side by side), `line break` (U+000B),
    `space` (any other), `letter` and `number` (beyond ASCII), `mark`, `format`, `control`, `astral` (beyond U+FFFF,
    a surrogate pair), `punctuation` and `symbol` (beyond INSERT_PUNCTUATION). A shape names them, so SHAPES proves
    the content an insert carries as well as its context: a class no recorded insert holds is the announced whole
    replace until a live run measures it (b2-live.txt, D1)."""
    out = {"spaces"} if "  " in t else set()
    for ch in t.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass"):
        if ch in "\n " or (ch.isascii() and ch.isalnum()) or ch in INSERT_PUNCTUATION:
            continue
        cat = unicodedata.category(ch)
        out.add({"\t": "tab", "\xa0": "nbsp", "\x0b": "line break"}.get(ch) or (
            "astral" if ord(ch) > 0xFFFF or cat == "Cs" else "space" if ch.isspace() else
            {"L": "letter", "N": "number", "M": "mark", "P": "punctuation", "S": "symbol"}.get(cat[0]) or
            ("format" if cat == "Cf" else "control")))
    return ",".join(sorted(out))


def _insert_text(t: str) -> str:
    """An insert's text by its newlines: `w` for a run of words, a newline as itself, each repeat of a newline and
    words after the first written `+`; then the classes of character it holds beyond plain words
    (`_insert_classes`)."""
    shape = re.sub(r"(\n+w)(?:\1)+", r"\1+", re.sub(r"[^\n]+", "w", t))
    classes = _insert_classes(t)
    return shape + (" " + classes if classes else "")


def request_shapes(doc: dict, requests: list[dict]) -> list[tuple]:
    """Each request of a batch as its shape: its kind and what it carries (an insert's newlines and the classes of
    character it holds beyond plain words, `_insert_text`; a style's fields and
    whether it is put on or taken off, a named style, a preset), and its context in the Doc as the requests before
    it in the batch left it: the kind of the paragraph it acts on, where in it (`start`, `end`, `inside`; a range
    `part` of one paragraph's text, all of it, `text`, or `paras` across paragraphs), and what stands right before
    and after it: a character's class, or `edge`; for a paragraph's own request, the kinds of the paragraphs beside
    it. The writer sends only shapes of SHAPES, each proven by the record, where the model of a Doc
    (tests/test_docmodel.py) gives at least one recorded case of it as Google did and none otherwise."""
    paras = _skeleton(doc)
    tables = [(el["startIndex"], el["endIndex"]) for el in doc.get("body", {}).get("content", []) if "table" in el]
    out = []

    def find(x: int) -> int:
        for n, p in enumerate(paras):
            if p["start"] <= x <= p["start"] + len(p["chars"]):
                return n
        return -1

    def char(n: int, off: int) -> str:
        p = paras[n]
        return p["chars"][off] if 0 <= off < len(p["chars"]) else "edge"

    def kind_at(n: int) -> str:
        return paras[n]["kind"] if 0 <= n < len(paras) else "edge"

    def shift(after: int, by: int) -> None:
        for p in paras:
            if p["start"] > after:
                p["start"] += by

    def a_row(name: str, body: dict) -> tuple:
        """A table row put in or deleted: the row it names, the header or one under it; what stands under that; and,
        for a row put in, what the row it names holds that the new one may take (`_row_looks`). What stands above a
        row deleted is not named: the request names no other row."""
        loc = body["tableCellLocation"]
        s, r = loc["tableStartLocation"]["index"], loc.get("rowIndex", 0)
        rows = [[p for p in paras if p["cell"] and p["cell"][:2] == (s, x)] for x in (r, r + 1)]
        if not rows[0]:
            return name, "", "outside", "", "", "", ""
        here, put = rows[0], name == "insertTableRow"
        kinds = ["header row" if r == 0 else "body row", "", "", "body row" if rows[1] else "edge"]
        start, end = here[0]["start"] - 2, here[-1]["start"] + len(here[-1]["chars"]) + 1
        look = {*here[0]["look"], *(c for p in here for c in p["chars"] if c != "plain")}
        at = r + (not put or bool(body.get("insertBelow")))  # the rows from this one on move
        x = end if at > r else start
        cols = len({p["cell"][2] for p in here})
        shift(x - 1, 1 + 2 * cols if put else start - end)
        for p in paras:
            if p["cell"] and p["cell"][0] == s and p["cell"][1] >= at:
                p["cell"] = (s, p["cell"][1] + (1 if put else -1), p["cell"][2])
        n = next(n for n, p in enumerate(paras) if p is (here[-1] if at > r else here[0])) + (at > r)
        paras[n - (0 if put else len(here)):n] = [{**here[0], "start": x + 2 + 2 * c, "chars": [], "cell": (s, at, c)}
                                                  for c in range(cols)] if put else []
        return name, ("below" if at > r else "above") if put else "", *kinds, ",".join(sorted(look)) if put else ""

    for r in requests:
        (name, body), = r.items()
        if name in ("insertTableRow", "deleteTableRow"):
            out.append(a_row(name, body))
            continue
        rng = body.get("range") or {}
        a = rng.get("startIndex", (body.get("location") or {}).get("index", -1))
        b = rng.get("endIndex", a)
        n = find(a)
        whole_table = next((e for s, e in tables if s == a), None) if name == "deleteContentRange" else None
        if whole_table is not None and any(p["start"] == whole_table and not p["chars"] and b == whole_table + 1
                                           for p in paras):  # a table and the empty paragraph after it (E2)
            out.append((name, "whole table", "outside", "", "", "", ""))
            paras[:] = [p for p in paras if not a <= p["start"] < b]
            shift(a, -(b - a))
            continue
        if n < 0 or "segmentId" in (body.get("location") or rng):
            out.append((name, "", "outside", "", "", "", ""))
            continue
        p, off = paras[n], a - paras[n]["start"]
        lead = 1 if p["kind"] == "code" and p["chars"][:1] == ["mark"] else 0
        if name == "insertText":
            text = _units16(body["text"])
            where = "start" if off <= lead else "end" if off == len(p["chars"]) else "inside"
            out.append((name, _insert_text(body["text"]), p["kind"], where, char(n, off - 1), char(n, off), ""))
            cls = char(n, off - 1) if off > 0 else char(n, off)
            cls = "plain" if cls in ("edge", "mark") else cls
            pieces, cur = [], []
            for u in text:
                if u == "\n":
                    pieces.append(cur)
                    cur = []
                else:
                    cur.append(cls)
            pieces.append(cur)
            head, tail = p["chars"][:off], p["chars"][off:]
            new = [dict(p, chars=head + pieces[0])]
            new += [{"start": 0, **{k: p[k] for k in ("kind", "cell", "look")}, "chars": c} for c in pieces[1:]]
            new[-1]["chars"] = new[-1]["chars"] + tail
            base = "para" if p["kind"] == "empty" else p["kind"]
            for q in new:  # a paragraph a newline made takes the kind of the one it was cut from; empty, none
                q["kind"] = "empty" if not q["chars"] and base in ("para", "quote") else base
            shift(p["start"], len(text))
            at = p["start"]
            for q in new:
                q["start"] = at
                at += len(q["chars"]) + 1
            paras[n:n + 1] = new
            continue
        char_level = name in ("deleteContentRange", "updateTextStyle")
        m = find(b if char_level else b - 1) if b > a else n  # a paragraph's request may take its newline
        whole = m == n and off <= lead and b - p["start"] >= len(p["chars"])
        where = "paras" if m != n else "text" if whole else "part"
        if name in ("deleteContentRange", "updateTextStyle"):
            q = paras[m] if m >= 0 else p
            over = {c for k in range(n, (m if m >= 0 else n) + 1) for i, c in enumerate(paras[k]["chars"])
                    if a <= paras[k]["start"] + i < b}  # what the range covers: a link put on a link (LK-001 D27)
            if name == "updateTextStyle" and "link" in body["fields"] and m == n and \
                    "link" in p["chars"][max(off - 2, 0):off] + p["chars"][b - p["start"]:b - p["start"] + 2]:
                over.add("link")  # or a link one space away from it: "beside another link"
            ctx = (p["kind"], where, char(n, off - 1), char(m, b - q["start"]) if m >= 0 else "edge",
                   next((c for c in ("link", "mark", "styled", "plain") if c in over), "edge"))
            if name == "updateTextStyle":
                fields = sorted(f.strip() for f in body["fields"].split(","))
                on = all(body.get("textStyle", {}).get(f) not in (None, False, {}) for f in fields)
                out.append((name, ",".join(fields) + (" on" if on else " off")) + ctx)
                if fields == ["foregroundColor"]:  # a colour is no class of its own: the words read after it
                    continue  # (`_skeleton`) are what they were
                for k in range(n, (m if m >= 0 else n) + 1):
                    s0 = paras[k]["start"]
                    for i in range(max(a - s0, 0), min(b - s0, len(paras[k]["chars"]))):
                        if paras[k]["chars"][i] != "mark":
                            paras[k]["chars"][i] = ("link" if "link" in fields else "styled") if on else "plain"
                continue
            taken = [x for x in paras[n:m] if x["chars"]] if m > n and n == off == 0 and b == q["start"] and \
                q.get("label") else []
            table = any(a <= s and e <= b for s, e in tables)
            if len(taken) > 1 or taken and table:  # everything above the footer (`_emptied`)
                out.append((name, "to the footer" + (", a table in it" if table else ""), *ctx[:-1], ""))
            else:
                out.append((name, "") + ctx)
            if m < 0:
                continue
            q = paras[m]
            joined = dict(q, start=p["start"]) if off == 0 and b == q["start"] else \
                dict(p, chars=p["chars"][:off] + q["chars"][b - q["start"]:])  # the first's kind, as Google keeps it
            paras[n:m + 1] = [joined]
            shift(a, -(b - a))
            continue
        last = m if m >= 0 else n
        variant = {"updateParagraphStyle": lambda: ("heading" if (body.get("paragraphStyle") or {}).get(
            "namedStyleType", "NORMAL_TEXT") != "NORMAL_TEXT" else "normal") if body.get("fields") == "namedStyleType"
                   else "fields " + ",".join(sorted(f.strip() for f in body["fields"].split(","))),  # PD-006's resets
                   "createParagraphBullets": lambda: body.get("bulletPreset", ""),
                   }.get(name, lambda: "")()
        out.append((name, variant, p["kind"], where, kind_at(n - 1), kind_at(last + 1), ""))
        if name == "insertTable":  # a newline, then the table, each cell an empty paragraph (E2 `table made`)
            rows, cols = body.get("rows", 0), body.get("columns", 0)
            cells = [{"start": a + 3 + r * (1 + 2 * cols) + 1 + 2 * c, "kind": "cell", "chars": [], "look": (),
                      "cell": (a + 1, r, c)}
                     for r in range(rows) for c in range(cols)]
            size = 3 + rows * (1 + 2 * cols)
            shift(p["start"], size)
            paras[n:n + 1] = [dict(p, chars=p["chars"][:off]), *cells,
                              dict(p, start=a + size, chars=p["chars"][off:])]
            continue
        for k in range(n, last + 1):
            q = paras[k]
            if name == "updateParagraphStyle" and variant in ("heading", "normal"):
                q["kind"] = "heading" if variant == "heading" else "para" if q["kind"] == "heading" else q["kind"]
            elif name == "createParagraphBullets":
                q["kind"] = "box" if variant == "BULLET_CHECKBOX" else "bullet"
            elif name == "deleteParagraphBullets" and q["kind"] in ("bullet", "box", "ordered"):
                q["kind"] = "para"
    return out


WORDLIKE = re.compile(r"[^\W_]+")


def _chars_of(tokens, heading: bool, breaks: bool = False) -> list[tuple]:
    """A unit's words as the Doc holds them: (character, styles, link) per UTF-16 unit. With `breaks`, the block
    rewrite's, a hard break as U+000B, which Google's import makes of one and `insertText` keeps (the live run's B1
    PA-001, both runs), where `proven` then holds the insert's place; else hole W8."""
    out = []
    for n, (text, styles, link) in enumerate(tokens):
        if text == BREAK and breaks:
            out.append(("\x0b", frozenset(), None))
            continue
        if text == BREAK:
            raise Whole("W8", "a hard break in a unit")
        if n and WORDLIKE.fullmatch(text) and WORDLIKE.fullmatch(tokens[n - 1][0]) and \
                tokens[n - 1][1:] == (styles, link):  # `[a](x)[b](x)`: the Doc holds one link, `ab`, one word
            raise Whole("unproven", "two words side by side of one style and link, which the Doc holds as one word")
        if "image" in styles:
            raise Whole("image", "in a unit's words")
        styles = frozenset(s for s in styles if s in STYLE_FIELDS and not (heading and s == "strong"))
        link = doc_target(link)
        if "code" in styles and len(styles) > 1:
            raise Whole("unproven", "a code span with another style")
        for u in _units16(text):
            out.append((u, styles, link))
    return out


def doc_target(link: str | None) -> str | None:
    """A link's target as the gdoc holds it, at Google's import and by `updateTextStyle` alike: one with no scheme
    given `http://` before it, `docs/setup.md` as `http://docs/setup.md`, `../x.md` as `http://../x.md`, `/x` as
    `http:///x`; an `#anchor` and one with a scheme as written (the fourth live run's G5 and H4, both runs; LK-009,
    LK-573 raw)."""
    if link is None or link.startswith("#") or re.match(r"(?i)^[a-z][a-z0-9+.-]*:", link):
        return link
    return "http://" + link


def _import_spaces(u: dict) -> list[tuple]:
    """A unit's tokens with each space inside one span of the file's, a style's or a link's, given that span's style
    and link, as Google's import gives it (EM-001, ST-001, TX-523 raw; the live run's B8 LK-001 F03, where the block
    rewrite left the space inside `[alpha link](...)` unlinked and the export wrote two links): the styles both words
    beside it hold of those open around it (`_inline`'s `spans`), the link where both words hold it. A space between
    two spans, `**a** **b**` or `[a](u) [b](u)`, is as it was, plain: no record measured it otherwise (gate round 1
    of PT-066 plan step 6, finding 3); and so is a space at a unit's edge."""
    tokens, spans = list(u["tokens"]), list(u.get("spans") or ())
    out, k = list(tokens), 0
    for n, (text, _, _) in enumerate(tokens):
        if text != " ":
            continue
        span = spans[k] if k < len(spans) else None
        k += 1
        before = next((x for x in reversed(tokens[:n]) if x[0] != " "), None)
        after = next((x for x in tokens[n + 1:] if x[0] != " "), None)
        if span is None or before is None or after is None:
            continue
        styles = frozenset(span[0]) & frozenset(before[1]) & frozenset(after[1])
        link = span[1] if span[1] is not None and before[2] == after[2] == span[1] else None
        out[n] = (text, styles, link)
    return out


def _style_requests(start: int, chars: list[tuple]) -> list[dict]:
    """`updateTextStyle` for each style and link the characters have, by runs."""
    reqs = []
    for name, (field, value) in STYLE_FIELDS.items():
        k = 0
        while k < len(chars):
            if name not in chars[k][1]:
                k += 1
                continue
            j = k
            while j < len(chars) and name in chars[j][1]:
                j += 1
            reqs.append({"updateTextStyle": {"range": {"startIndex": start + k, "endIndex": start + j},
                                             "textStyle": {field: value}, "fields": field}})
            k = j
    k = 0
    while k < len(chars):
        if chars[k][2] is None:
            k += 1
            continue
        j = k
        while j < len(chars) and chars[j][2] == chars[k][2]:
            j += 1
        if not sendable_target(chars[k][2]):
            raise Whole("unproven", f"a link to `{chars[k][2]}`, a kind of target no request was measured writing")
        reqs.append({"updateTextStyle": {"range": {"startIndex": start + k, "endIndex": start + j},
                                         "textStyle": {"link": {"url": chars[k][2]}}, "fields": "link"}})
        k = j
    return reqs


# The link targets `updateTextStyle` was measured putting on, as the gdoc holds them (`doc_target`), by the characters
# each part held; Google stored and exported every one as sent, both runs (its export writes a parenthesis `\(`, which
# md2gdoc reads through). A path, a query and a fragment: letters and digits of ASCII, `- . _ ~`, every sub-delimiter
# `! $ & ' ( ) * + , ; =`, `:` and `@`, and an escape `%XX` (the record; the live run's L1, L2); a non-ASCII letter only
# escaped, as md2gdoc's reader sends it (L2: `über` held as `%C3%BCber`); `/` and `?` in a query and a fragment (L2)
_PCHAR = r"(?:[A-Za-z0-9._~!$&'()*+,;=:@-]|%[0-9A-Fa-f]{2})"
_REST = rf"(?:\?(?:{_PCHAR}|[/?])*)?(?:#(?:{_PCHAR}|[/?])*)?"  # a query, then a fragment
_ADDRESS = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"
TARGET_FORMS = (
    ("https: a host of any case, an IPv4 one, a port, a user part, then a path, a query and a fragment",
     rf"https://(?:(?:{_PCHAR})*@)?[A-Za-z0-9.-]+(?::[0-9]+)?(?:/{_PCHAR}*)*{_REST}",
     "the record; the live run's L1, L2"),
    ("http, a host (`localhost` and a port among them) or a target the md gave no scheme (`../x.md`, `./x.md`, `/x`, "
     "`x.md#part`, `x.md?q=1`, `folder/`, `docs/a,b+c@d=e.md`), with a query and a fragment",
     rf"http://(?!//|[?#]|$)(?:{_PCHAR}|/)*{_REST}", "the live run's J items, L1, L2"),
    ("mailto: one address or more, with headers (`subject`, `cc`, `body`)",
     rf"mailto:{_ADDRESS}(?:,{_ADDRESS})*(?:\?[A-Za-z-]+=(?:{_PCHAR}|/)*(?:&[A-Za-z-]+=(?:{_PCHAR}|/)*)*)?",
     "the live run's L1, L2"),
    ("an `#anchor`, of letters, digits, `- . _ :` and escapes", r"#(?:[A-Za-z0-9._:-]|%[0-9A-Fa-f]{2})+",
     "the live run's G5, L2"),
)


def sendable_target(url: str) -> bool:
    """Whether `updateTextStyle` may put a link to `url` on, the target as the gdoc holds it (`doc_target`): one of
    TARGET_FORMS, every character of it one a request was measured putting on in that part. Refused: any other scheme
    (`ftp:`, `tel:`, `file:`; `C:/x` and `a:b` read as one), an empty target, `//host`, a query or a fragment alone,
    and any character no request sent: a space, `< > " [ ] { } | \\ ^`, a backtick, a non-ASCII letter not
    escaped, a lone `%`. md2gdoc's reader escapes each of those in an md link (`%20`, `%7C`, `%5B`, `%C3%BC`, `%25`),
    so a link the md writes with them is sent escaped, a form measured; the brackets of an IPv6 host, `[::1]`, it
    leaves, and that host stays refused, as does a host name with a `_`."""
    return any(re.fullmatch(form, url) for _, form, _ in TARGET_FORMS)


def _inherits(old: list[tuple], i: int, j: int, heading: bool) -> list[tuple]:
    """The styles and link new words put in at `i`, in place of old[i:j], may take (R6, "Styles of new words"): the
    character's before them, its link only inside the link (LK-001, FT-563 raw D09); at a paragraph's start the
    first character's but its link (the live run's M3, both runs); and the replaced words' but their link (EM-001
    raw D01)."""
    out = []
    if i > 0:
        styles, link = old[i - 1][1], old[i - 1][2]
        if link is not None and not (j < len(old) and old[j][2] == link):
            link = None
        out.append((styles, link))
    elif old:
        out.append((old[0][1], None))
    if j > i and not heading:
        out.append((old[i][1], None))
    return out


def _joins(cp: int, before: int | None, regional: int) -> bool:
    """Whether a code point belongs to the grapheme cluster of the one before it: a combining mark, a zero width
    joiner and what follows one, a variation selector, an emoji modifier, a tag, the second of a pair of regional
    indicators."""
    return before is not None and (unicodedata.category(chr(cp)).startswith("M") or cp == 0x200D or before == 0x200D
                                   or 0xFE00 <= cp <= 0xFE0F or 0xE0100 <= cp <= 0xE01EF or 0x1F3FB <= cp <= 0x1F3FF
                                   or 0xE0020 <= cp <= 0xE007F or (0x1F1E6 <= cp <= 0x1F1FF and regional % 2 == 1))


def clusters(units: list[str]) -> set[int]:
    """The offsets in a text's UTF-16 code units where a change may begin or end: between two grapheme clusters, so
    never inside a surrogate pair, which Google refuses to cut ("Deleting one code unit of a surrogate pair" is a
    400 in the reference of `DeleteContentRangeRequest`), nor inside a character a joiner, a mark or a selector makes
    of several."""
    out, pos, before, regional = {0, len(units)}, 0, None, 0
    for ch in "".join(units).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass"):
        cp = ord(ch)
        if not _joins(cp, before, regional):
            out.add(pos)
        regional = regional + 1 if 0x1F1E6 <= cp <= 0x1F1FF else 0
        pos += 2 if cp > 0xFFFF else 1
        before = cp
    return out


def _common(old: list[str], new: list[str]) -> tuple[int, int]:
    """The units two texts share at their start and at their end, each cut back to a cluster's edge on both."""
    i = 0
    while i < min(len(old), len(new)) and old[i] == new[i]:
        i += 1
    j = 0
    while j < min(len(old), len(new)) - i and old[-1 - j] == new[-1 - j]:
        j += 1
    bo, bn = clusters(old), clusters(new)
    while i > 0 and (i not in bo or i not in bn):
        i -= 1
    while j > 0 and (len(old) - j not in bo or len(new) - j not in bn):
        j -= 1
    return i, j


# Characters a request may write: of the control, format, private and unassigned ones, those Google's import kept
# (TX-005, TX-006 raw: U+200B, U+200D, U+200E, U+200F, U+202C, U+202E, U+FEFF in a line; CB-306 raw: U+200C and
# U+2060 in code; CB-309, CB-310, CB-012 raw: U+0085, U+007F and a tab in code). It dropped U+000C, U+0001, U+0008,
# U+001B and U+0000 in code (CB-309 to CB-311 raw) and the code mark U+E907 (TX-566 raw), and no case holds the others
# (a soft hyphen, a tag, a word joiner's kin). The live run's D2 measured the rest, each imported and sent by
# insertText, both runs: kept, a soft hyphen U+00AD, the tags of a flag (U+E0062, U+E0065, U+E0067, U+E006E,
# U+E007F), U+2061 to U+2064, U+202A, U+202B, U+202D and U+FFFC; dropped by both, a private-use U+E000, U+0001,
# U+0008 and U+001B. Any other is written by the announced whole replace (`unwritable`).
KEPT_CHARACTERS = frozenset("\u200b\u200c\u200d\u200e\u200f\u202c\u202e\u2060\ufeff\t\x7f\x85"
                            "\u00ad\U000e0062\U000e0065\U000e0067\U000e006e\U000e007f\u2061\u2062\u2063\u2064"
                            "\u202a\u202b\u202d\ufffc")


def unwritable(chars) -> None:
    """Raises Whole("unproven") for words to be written that hold a character no recorded or live case shows Google
    keeping: a control, format, private-use or unassigned character not of KEPT_CHARACTERS; and U+FFFC, which Google
    keeps (D2) but the reading takes for an image, so a Doc holding it as text no longer reads as its export."""
    for c in chars:
        if c == "\ufffc" or (c not in KEPT_CHARACTERS and unicodedata.category(c) in ("Cc", "Cf", "Co", "Cn")):
            raise Whole("unproven", f"U+{ord(c):04X} in the words written, a character no recorded case shows Google "
                                    f"keeping" if c != "\ufffc" else "U+FFFC in the words written, which the "
                                    "reading of a Doc takes for an image")


def _rewrite(p: dict, new: list[tuple], heading: bool, taken: bool = False) -> list[dict]:
    """One paragraph's characters made `new`: the smallest delete and insert, then each style set; a style or link
    taken off words, or one new words would take and must not have, taken off (W11, `_unstyle_requests`). With
    `taken`, a style every character new words take from beside them holds is not set on them again (a header row's
    bold, which they take from the words before them, R6)."""
    old = [(u, s - ({"strong"} if heading else set()), link) for u, s, link in p["chars"]]
    start = p["start"]
    i, j = _common([c[0] for c in old], [c[0] for c in new])
    o2, n2 = len(old) - j, len(new) - j
    reqs: list[dict] = []
    # The characters kept: a style or link put on is set, one taken off is the whole replace
    kept = [(k, k) for k in range(i)] + [(o2 + k, n2 + k) for k in range(j)]
    new = list(new)
    for ko, kn in kept:  # a space the Doc's link holds, between two words of one link of the file's: that link's, as
        # Google's import gives such a space its words' link (`Doc.parse`), so an address changed is no link taken off
        if new[kn][0] == " " and new[kn][2] is None and old[ko][2] is not None and 0 < kn < len(new) - 1 and \
                new[kn - 1][2] is not None and new[kn - 1][2] == new[kn + 1][2]:
            new[kn] = (new[kn][0], new[kn][1], new[kn - 1][2])
        if new[kn][0] == " " and 0 < kn < len(new) - 1 and old[ko][1] & new[kn - 1][1] & new[kn + 1][1] - new[kn][1]:
            # and a style the Doc's space holds between two words of the file's that hold it: theirs, as the import
            # gives it (EM-001: `*beta italic*`), and as the export writes it either way
            new[kn] = (new[kn][0], new[kn][1] | (old[ko][1] & new[kn - 1][1] & new[kn + 1][1]), new[kn][2])
    # A link's address changed is put on as the new one (the live run's C6 (b), both runs); a style or a link taken
    # off kept words is taken off by `updateTextStyle` (W11, both runs, each style and the link in a paragraph)
    inserted = new[i:n2]
    if inserted and i == 0 and j and old[o2][1:] != new[n2][1:]:  # the new words would take the style the word
        # after them is given first (`restyle` below, sent before the insert): no request order for it is measured
        raise Whole("unproven", "words put first in a paragraph whose first word kept gains or loses a style or link")
    unwritable(_plain(inserted))
    _white_written(_plain(inserted))
    off: list[tuple] = []  # for each inserted character, the styles and the link it would take and must not have
    if inserted:
        cands = _inherits(old, i, o2, heading and p["named"] != "NORMAL_TEXT")  # a heading already: made one after
        if not old and p["cell"] is not None:  # in an empty cell its newline's, which a row added may have given it
            cands = [(_styles_of(p["newline"]), None)]
        off = [(set().union(*(styles - c[1] for styles, _ in cands)),
                any(link is not None and c[2] is None for _, link in cands)) for c in inserted]

    def restyle(pairs):
        """A style or link put on or taken off characters kept, at their index in the Doc as it was, one request
        a run."""
        out = []
        k = 0
        while k < len(pairs):
            j = k + 1
            while j < len(pairs) and pairs[j][0] == pairs[j - 1][0] + 1:
                j += 1
            add = [(new[kn][0], new[kn][1] - old[ko][1], new[kn][2] if new[kn][2] != old[ko][2] else None)
                   for ko, kn in pairs[k:j]]
            out += _unstyle_requests(start + pairs[k][0], [(old[ko][1] - new[kn][1], old[ko][2] is not None and
                                                            new[kn][2] is None) for ko, kn in pairs[k:j]])
            out += _style_requests(start + pairs[k][0], add)
            k = j
        return out

    reqs += restyle([(ko, kn) for ko, kn in kept if ko >= o2])  # after the change: sent before it
    if o2 > i:
        reqs.append({"deleteContentRange": {"range": {"startIndex": start + i, "endIndex": start + o2}}})
    if inserted:
        reqs.append({"insertText": {"location": {"index": start + i}, "text": _plain(inserted)}})
        reqs += _unstyle_requests(start + i, off)  # what the new words took beside them and must not have (W11)
        given = set.intersection(*(set(c[0]) for c in cands)) if taken and cands else set()
        reqs += _style_requests(start + i, [(u, st - given, link) for u, st, link in inserted])
    reqs += restyle([(ko, kn) for ko, kn in kept if ko < i])  # before the change: its indexes do not move
    return reqs


# A style or the link taken off words, as the live run's W11 sent it, each in a paragraph, both runs, Google's Doc and
# export as the model gives them: a style by its field false, the code font and the link by their field cleared
UNSTYLE_FIELDS = {"strong": ("bold", {"bold": False}), "em": ("italic", {"italic": False}),
                  "s": ("strikethrough", {"strikethrough": False}), "code": ("weightedFontFamily", {}),
                  "link": ("link", {})}


def _unstyle_requests(start: int, chars: list[tuple]) -> list[dict]:
    """`updateTextStyle` taking off each style and the link characters hold and must not, by runs: `chars` is,
    for each character from `start`, (the styles to take off, whether to take its link off)."""
    if any(set(c[0]) - set(UNSTYLE_FIELDS) for c in chars):
        raise Whole("W11", "a style taken off words that no request was measured taking off")
    reqs = []
    for name, (field, style) in UNSTYLE_FIELDS.items():
        k = 0
        while k < len(chars):
            if not (chars[k][1] if name == "link" else name in chars[k][0]):
                k += 1
                continue
            j = k
            while j < len(chars) and (chars[j][1] if name == "link" else name in chars[j][0]):
                j += 1
            reqs.append({"updateTextStyle": {"range": {"startIndex": start + k, "endIndex": start + j},
                                             "textStyle": dict(style), "fields": field}})
            k = j
    return reqs


class _Plan:
    """The requests of one push, by place: each change's requests, kept with the index it acts at, sent from the
    last place to the first (R6, "The batch"); and what the Doc's units should read after them, each as its reading
    and what the Doc holds of it beyond (`held`): the closing check compares both on every unit."""

    def __init__(self, E: list, doc: dict):
        self.doc = doc
        self.parts: list[tuple[int, int, list[dict]]] = []
        self.held = held(E)
        self.expect: list = [(reading(u), h) for u, h in zip(E, self.held)]
        self.edits: dict = {}  # export index -> (reading, held) after; None deleted
        self.added: dict = {}  # export index (-1 for the top) -> (reading, held) of each unit put after it
        self.before_next: set = set()  # export indexes new paragraphs are written before (`_new_before`)
        self.literal = False  # a block written in its literal form, its lines paragraphs side by side by design
        self.stops: set = set()  # where each delete of a unit in place ends (`_delete`, `_breaks_kept`)
        self.passed: list[dict] | None = None  # the requests `checked` passed, the only ones `push_b` sends
        self.blocks: list[dict] = []  # each block rewritten (PD-006, `_rewrite_block`): its name, range and requests
        # a code block a rewrite keeps, its lines written in place (`_rewrite_around_code`): named by a refusal, as a
        # block is, but no block rewrite, so its comments stay where they are, as `_change`'s in place do
        self.kept_code: list[dict] = []

    @functools.cached_property
    def looks(self) -> dict:
        return _row_looks(self.doc)

    def add(self, at: int, reqs: list[dict]) -> None:
        if reqs:
            self.parts.append((at, len(self.parts), reqs))

    def wordless(self) -> bool:
        """Whether a paragraph or a heading it writes holds no word (`[](address)`), which the Doc shows as no unit, or
        opens or ends with a line of none, which the export does not show: the closing check would reject either, so
        it is never sent."""
        written = [*(r for r in self.edits.values() if r is not None), *(r for x in self.added.values() for r in x)]
        for (kind, tokens), _ in (r for r in written if r[0][0][0] in ("para", "heading", "item")):
            lines = "".join("\n" if tok[0] == BREAK else tok[0] for tok in tokens).split("\n")
            if not (lines[0].strip() and lines[-1].strip()) and (kind[0] != "item" or len(lines) > 1):
                return True
        return False

    def requests(self) -> list[dict]:
        out = []
        for _, _, reqs in sorted(self.parts, key=lambda x: (-x[0], x[1])):
            out += reqs
        return out

    def expected(self) -> list:
        out = list(self.added.get(-1, []))
        for k, r in enumerate(self.expect):
            if k in self.edits:
                if self.edits[k] is not None:
                    out.append(self.edits[k])
            else:
                out.append(r)
            out += self.added.get(k, [])
        # `held`'s blank line between two items is one of the item and the item before it: an item the Doc kept
        # whose item before it the write deleted, or put a unit of another kind or list before, reads tight (the
        # fifth repair, item 3: a loose item kept, the list before it deleted, was a false exit 3). Of one list by the
        # character the export writes (`_exported_mark`), as `held` reads it: `held` keeps none for a box, and a box
        # compared by that none, after a `-` item, read tight here and loose in the Doc (the eleventh repair)
        mark = lambda x: _exported_mark(x[0][0], x[1][0][1])  # noqa: E731
        for k, (r, h) in enumerate(out):
            if h[0][:1] == ("item",) and len(h[0]) > 4:  # `held`'s "apart", the file's alone (the twelfth repair)
                out[k] = (r, h) = (r, (h[0][:4], *h[1:]))
            if h[0][:1] == ("item",) and h[0][3]:
                j = k - 1  # the unit `held` reads the item after: a code block (Google's export puts one an item
                while j >= 0 and out[j][1][0][:1] in (("info",), ("front",), ("align",)):  # holds at the margin),
                    j -= 1  # front matter or a table's first row may stand between
                p = out[j] if j >= 0 else None
                if p is None or p[1][0][:1] != ("item",) or p[0][0][4] != r[0][4] or mark(p) != mark((r, h)):
                    out[k] = (r, (h[0][:3] + (False,), *h[1:]))
        return out


def _literal(state: str) -> str:
    return {"ticked": "[x] ", "resolved": "[-] "}.get(state, "")


def _box(plan: _Plan, e: dict, du: dict, a: dict, words: list[tuple], tick: str) -> list[tuple]:
    """A box's state written (R6, the tick rows and "A task list, the whole outcome"): the Doc's real tick against
    the file's state, and the tool's literal `[x] ` or `[-] ` in front of the words. Returns the words with the
    literal the item is to show."""
    p = du["paras"][0]
    real, want = e["kind"][2], a["kind"][2]
    if tick == "replace" and (want != real or e.get("said")):
        raise Whole("tick")
    if real == "ticked" and want != "ticked":
        # R6 writes it by its bullet taken off and made again over the item's text, its newline left out, one batch
        # (pilot 12). Google gave the item a list of its own, as the model does, in two pilot runs, in all four of the
        # live run's C5 (the first, the middle and the last item of three, and a list of one; both runs), in E1
        # TL-001 F24 and in the fifth live run's K3 (between two boxes, ticked and open, `[ ]` and `[-]`, both runs,
        # every other tick kept); it kept it in its list in pilot 12's TL-001, after a `createParagraphBullets` alone
        # over the item that md2gdoc never sends, which is no evidence of this (tests/test_docmodel.py
        # `NOT_MD2GDOC_S`). The export shows no list id: the item stays an open box in its place
        if du["paras"][0]["level"] or a["kind"][4] > 1:
            raise Whole("W3", "an untick of a nested item")
        if e.get("said") or not words:
            raise Whole("model", "an untick of a real tick beside the tool's literal, or of an item with no words, "
                                 "which the pair has no text to act on")  # the first, hole W1 of PD-005
    lit = "" if want == "ticked" and real == "ticked" else _literal(want)
    return [(u, frozenset(), None) for u in _units16(lit)] + words


def _change(plan: _Plan, k: int, e: dict, du: dict, a: dict, cfg: dict, b: dict | None = None,
            held_a: tuple | None = None) -> None:
    """One unit of the Doc made the file's unit `a` (R6's rows for words, styles, kinds and boxes), `b` the file's
    unit it was: its words written as the file has them, white space and all (`_merged_runs`), and what the Doc's
    unit must then hold: what it held beyond its words (`held`), but the file's where its kind changed, and the white
    space written."""
    ek, ak = e["kind"], a["kind"]
    _not_a_footnote(du, "changed")
    runs = _merged_runs(e, b, a)
    tokens = _with_runs(a, runs)
    extras = plan.held[k][0] if reading(e)[0][0] == reading(a)[0][0] or held_a is None else held_a[0]
    plan.edits[k] = (reading(a), (extras, tuple(r for r in runs if _counts(r)), plan.held[k][2], plan.held[k][3]))
    if ak[0] == "code" and ek[0] == "code":  # the Doc's block stays where it stands, at the margin (CB-018 raw)
        plan.edits[k] = ((ek, reading(a)[1]), plan.held[k])  # a code line is its exact text: no run to spell
        return _code(plan, du, [t[0] for t in a["tokens"]])
    if ak[0] == "row" and ek[0] == "row":
        cells = _cells(tokens)
        if len(cells) != len(du["paras"]):
            raise Whole("W5", "a column added or deleted")
        head = all(p["cell"] and p["cell"][1] == 0 for p in du["paras"])
        if head:  # a table's first row: Google holds its every word bold, and its export says none (`_header_reading`)
            plan.edits[k] = (_header_reading(a), plan.edits[k][1])
        for p, toks in zip(du["paras"], cells):
            words = _doc_edges(p, _chars_of(_trim(toks), False), False)
            if head:  # its words written bold, as Google's import makes them, never a bold taken off the others
                # (the every-case fuzz of a person's formatting, seed 7, trial 4142: `**the**` put in a header cell,
                # and since the fourth live run proved a style over a cell's whole text, `w1q` beside it unbolded)
                words = [(u, st | {"strong"}, link) for u, st, link in words]
            plan.add(p["start"], _cell_again(plan.doc, p, words) if cfg.get("block") else _rewrite(p, words, False,
                                                                                                    head))
        return
    if ak[0] == "html":
        ak = ("para",) + ak[1:]
    if not a["tokens"] and ak[0] != "item":
        raise Whole("W2", f"a {ak[0]} emptied of words, which the Doc would show as no unit")
    if ek[0] not in ("para", "heading", "item") or ak[0] not in ("para", "heading", "item"):
        raise Whole("W2", f"a {ek[0]} made a {ak[0]}")
    if len(du["paras"]) > 1:
        raise Whole("W8", "a paragraph the Doc holds as lines joined by a hard break")
    if ek[3] != ak[3] or ek[3] > 1:
        raise Whole("new_block", "a quote") if ak[3] > ek[3] else Whole("W2", "a quote's depth changed")
    p = du["paras"][0]
    heading = ak[0] == "heading"
    if p["objects"]:
        raise Whole("footnote" if "footnoteReference" in p["objects"] else "image", "in a changed unit")
    words = _doc_edges(p, _chars_of(tokens, heading), heading)
    if p.get("mark") and words and (not p["chars"] or words[0][0] != p["chars"][0][0]):
        raise Whole("unproven", "words put first in a heading that shares a code block's closing mark, after the "
                                "mark, whose style no recorded case shows them taking")
    reqs: list[dict] = []
    if ek[0] == "item" and ak[0] == "item":
        if ek[1] != ak[1] and not ({ek[1], ak[1]} <= {"bullet"}):
            raise Whole("W3", "an item of one list made one of another")
        if (ek[2] == "") != (ak[2] == ""):
            raise Whole("W3", "one item of a bullet list made a box, or a box a bullet item")
        if ek[4] != ak[4]:
            raise Whole("W3", "an item nested or brought out")
        if ak[2]:
            lit = len(words)
            words = _box(plan, e, du, a, words, cfg.get("tick", "literal"))
            if len(words) != lit and words[len(words) - lit][0].isspace():
                raise Whole("held", "white space at a box's start beside the tool's literal tick")
        reqs = _rewrite(p, words, False)
        if ek[2] == "ticked" and ak[2] != "ticked":  # a real tick unticked: R6's pair over the text (`_box`)
            rng = {"startIndex": p["start"], "endIndex": p["start"] + len(words)}
            reqs += [{"deleteParagraphBullets": {"range": rng}},
                     {"createParagraphBullets": {"range": dict(rng), "bulletPreset": "BULLET_CHECKBOX"}}]
        plan.add(p["start"], reqs)
        return
    if ek[0] == "item" or ak[0] == "item":
        if ek[0] == "heading" or ak[0] == "heading":
            raise Whole("W2", "an item made a heading or a heading an item")
        if ak[0] == "item":  # a paragraph made an item (pilot 14; PA-001 raw D34)
            if ak[1] == "ordered" or ak[4] > 1:
                raise Whole("W4" if ak[1] == "ordered" else "W3", "a paragraph made a numbered or nested item")
            if "list" in _beside(plan.doc, p["start"], p["end"], past_empty=True):  # no measurement of a list one
                raise Whole("W2", "a paragraph made an item beside a list it would join")  # empty paragraph away
            preset = _bulleted(a)
            if ak[2] and ak[2] != "open":
                raise Whole("tick") if cfg.get("tick") == "replace" else \
                    Whole("unproven", "a paragraph made a ticked box")
            reqs = _rewrite(p, words, False)
            plan.add(p["start"], reqs + [{"createParagraphBullets": {
                "range": {"startIndex": p["start"], "endIndex": p["start"] + len(words) + 1},
                "bulletPreset": preset}}])
            return
        reqs = _rewrite(p, words, False)  # an item made a paragraph (TL-001 raw D35)
        if "text" in _beside(plan.doc, p["start"], p["end"]):
            raise Whole("W2", "an item made a paragraph beside a paragraph it would join")
        if p["level"]:
            raise Whole("W3", "a nested item made a paragraph")
        plan.add(p["start"], reqs + [{"deleteParagraphBullets": {
            "range": {"startIndex": p["start"], "endIndex": p["start"] + len(words) + 1}}}])
        return
    if ek[0] == "heading" and ak[0] == "para":
        raise Whole("W2", "a heading made a paragraph")
    if ak[0] == "heading" and ek[1] != ak[1]:  # a paragraph made a heading, or a heading's level (HD-001; PA-001 D30)
        reqs = _rewrite(p, words, True)
        end = p["start"] + len(words) + 1
        level = int(ak[1][1:])
        plan.add(p["start"], reqs + [{"updateParagraphStyle": {
            "range": {"startIndex": p["start"], "endIndex": end},
            "paragraphStyle": {"namedStyleType": f"HEADING_{level}"}, "fields": "namedStyleType"}}]
            + _style_requests(p["start"], words))
        return
    plan.add(p["start"], _rewrite(p, words, heading))


def _cells(tokens: list) -> list[list]:
    """A table row's tokens by cell. Raises Whole for a `|` in a code span, which Google's export of a cell writes
    with no escape (TB-004 raw), so that the row would read back as one of more cells."""
    out: list[list] = [[]]
    for t in tokens:
        if "|" in t[0] and "code" in t[1]:
            raise Whole("mapping", "a `|` in a code span in a table cell")
        if t[0] == "|" and "cell" in t[1]:
            out.append([])
        else:
            out[-1].append(t)
    return out[:-1]


def _cell_again(doc: dict, p: dict, words: list[tuple]) -> list[dict]:
    """A cell's words changed by the smallest change (`_rewrite`), or, where a request of that is not proven, by its
    whole text deleted and written again, if the text opens plain, so that the new words take no style."""
    try:
        reqs = _rewrite(p, words, False)
        if not p["chars"] or p["raw"][0] or all(proven(x) for x in request_shapes(doc, reqs)) and \
                not _greens_wrong(doc, reqs)[0]:  # (code words it puts in, left without the green they are owed and
            # no request proven to give it there, as `_fill` gives it: language.md at bc6df1e047, 8527450621)
            return reqs
    except Whole:
        if not p["chars"] or p["raw"][0]:
            raise
    unwritable(_plain(words))
    _white_written(_plain(words))
    return [{"deleteContentRange": {"range": {"startIndex": p["start"], "endIndex": p["end"] - 1}}},
            *_fill([(p["start"], words, frozenset())])]


def _new_cells(a: dict, h: tuple) -> list[list[tuple]]:
    """A new table row's cells as characters to write (`_chars_of`); `h` is what the file's row holds beyond its words
    (`held`). Raises Whole for what no request is proven to write in a cell."""
    if re.search(r"(?<!\\)\[\^", "".join(a["src"])):
        raise Whole("footnote", "a new footnote")
    if h[2] or h[3]:
        raise Whole("image", "in a new table row") if h[2] else Whole("held", _held_differs(h, h[:3] + ((),)))
    out = [_chars_of(_trim(cell), False) for cell in _cells(_with_runs(a, _runs(a)))]
    for words in out:
        unwritable(_plain(words))
        _white_written(_plain(words))
    return out


def _new_rows(plan: _Plan, D: list, k: int, new: list[dict], hnew: list[tuple]) -> None:
    """Rows the file added to a table, after the Doc's row `k`, each as the live run's W5 put one in (both runs, after
    a last row; TB-001 and TB-558 raw D36, after one with a row under it): `insertTableRow` below row `k`, which gives
    empty cells of that row's, then each cell's words, the last cell first, then their styles; of several rows each
    right below row `k`, then the words of all. Where row `k` is the header, or holds what the new row would take
    (`_row_looks`), above the row under it, if that one is plain; no such request is measured, so `proven` holds it."""
    start, r, _ = D[k]["paras"][0]["cell"]
    looks, under = plan.looks, (start, r + 1)
    if any({"rowSpan", "columnSpan"} & _names(own) for (s, _), (own, _) in looks.items() if s == start):
        raise Whole("W5", "a row added to a table with merged cells")
    above = any(looks[start, r]) and not any(looks.get(under, ("none",)))
    if "tableHeader" in _names(looks[start, r][0]) and under not in looks:  # a row under the header alone: Google
        # makes it a second header row (the fourth live run's H2 `a row under the header alone`, both runs); under a
        # header with body rows it is put in above the first of them, which Google keeps a body row (H2 `rows put in
        # or deleted`, both runs)
        raise Whole("W5", "a row put in under a table's header row alone, which Google makes a second header row")
    cells = [_new_cells(a, h) for a, h in zip(new, hnew)]
    cols, at = len(D[k]["paras"]), D[k]["paras"][-1]["end"]
    if any(len(row) != cols for row in cells):
        raise Whole("W5", "a column added or deleted")
    takes = [_row_takes(p) for p in D[k + above]["paras"]]
    reqs = [{"insertTableRow": {"insertBelow": not above, "tableCellLocation": {
        "tableStartLocation": {"index": start}, "rowIndex": r + above * (1 + n), "columnIndex": 0}}}
        for n in range(len(new))]
    reqs += _fill([(at + 2 + n * (1 + 2 * cols) + 2 * c, words, takes[c]) for n, row in enumerate(cells)
                   for c, words in enumerate(row)])
    plan.added[k] = [*((reading(a), (h[0], h[1], (), ())) for a, h in zip(new, hnew)), *plan.added.get(k, [])]
    plan.add(at, reqs)


def _row_takes(p: dict) -> frozenset:
    """The styles the words put in a new row's cell take from the cell of the row it is made beside, `p` its
    paragraph: its first character's, a link not, nor the link's colour and underline; of a cell with no words, its
    newline's (the fourth live run's G4, both runs: under a cell that opens bold, italic, struck or in code font and
    green, the words take those; under one that opens with a link, or with plain words before a styled one, none)."""
    return _styles_of(p["raw"][0] if p["chars"] and p["raw"] else p["newline"])


def _fill(places: list[tuple], header: int = 0) -> list[dict]:
    """The requests that fill new empty cells, each (its index, its words, the styles its words would take and, but
    for those they have, must not keep), the first `header` of them a header's, which is bold: the words, the last cell
    first, so no index moves; then each cell's styles, a code span's green before its font."""
    reqs = [{"insertText": {"location": {"index": i}, "text": _plain(words)}} for i, words, _ in reversed(places)
            if words]
    moved = 0
    for n, (i, words, takes) in enumerate(places):
        reqs += _color_requests(i + moved, [CODE_COLOR if "code" in c[1] and c[2] is None else None for c in words])
        reqs += _unstyle_requests(i + moved, [(takes - c[1], False) for c in words])
        if "code" in takes:  # the code span's green they take with its font, taken off words that are not code
            reqs += _uncolor_requests(i + moved, ["code" not in c[1] for c in words])
        reqs += _style_requests(i + moved, [(u, styles | ({"strong"} if n < header else set()), link)
                                            for u, styles, link in words])
        moved += len(words)
    return reqs


def _doc_edges(p: dict, words: list[tuple], heading: bool) -> list[tuple]:
    """`words` with the white space the Doc's paragraph `p` holds at its start and its end put around them, as the
    Doc holds it, style and all: the reading drops it, so the file's words never hold it (R5's carry reads the Doc's
    text without it), and a write that does not change it keeps it (`held`'s edges, which the closing check
    compares)."""
    chars = [(u, s - ({"strong"} if heading else set()), link) for u, s, link in p["chars"]]
    i = 0
    while i < len(chars) and chars[i][0].isspace() and chars[i][0] not in "\n\x0b":
        i += 1
    j = len(chars)
    while j > i and chars[j - 1][0].isspace() and chars[j - 1][0] not in "\n\x0b":
        j -= 1
    return chars[:i] + words + chars[j:]


# The preset a new `-` list is made with. The live run's D5 (c) made a list of two and of three items again with
# seven presets, both runs: three gave glyphs Google's export writes `-` (BULLET_ARROW_DIAMOND_DISC,
# BULLET_ARROW3D_CIRCLE_SQUARE, BULLET_LEFTTRIANGLE_DIAMOND_DISC), the others `*`. The first two alike at the first
# level, the only one the writer makes a new list at (a new nested item is hole W3); BULLET_ARROW_DIAMOND_DISC is
# taken since the glyphs of its other levels, ◆ and ●, are each measured, both exporting `*` at a first level
# (BULLET_DIAMOND_CIRCLE_SQUARE, BULLET_DISC_CIRCLE_SQUARE), where BULLET_ARROW3D_CIRCLE_SQUARE's ○ and ■ are
# measured at no level: what a later nested item of it would read as is known to need a measurement.
DASH_PRESET = "BULLET_ARROW_DIAMOND_DISC"


def _bulleted(a: dict) -> str:
    """The preset `createParagraphBullets` makes the file's new item with: `BULLET_DISC_CIRCLE_SQUARE`, whose glyph
    the export writes `*` (pilot 14; D5), for a `*` item; DASH_PRESET for a `-` one (D5 (c)); `BULLET_CHECKBOX` for a
    box, `- [ ]` whatever its character. A `+` item has no preset measured to give it, so no way but the whole
    replace, which gives the file's (`held`)."""
    if a["kind"][2]:
        return "BULLET_CHECKBOX"
    m = _LIST_MARK.match(a["src"][0]) if a.get("src") else None
    mark = m.group(1) if m else None
    if mark == "-":
        return DASH_PRESET
    if mark and mark != "*":
        raise Whole("held", f"a new list of `{mark}` items, where no preset is measured to give `{mark}`")
    return "BULLET_DISC_CIRCLE_SQUARE"


def _trim(tokens: list) -> list:
    tokens = list(tokens)
    while tokens and tokens[0][0] != BREAK and tokens[0][0].isspace():
        tokens = tokens[1:]
    while tokens and tokens[-1][0] != BREAK and tokens[-1][0].isspace():
        tokens = tokens[:-1]
    return tokens


def _counts(run: str) -> bool:
    """Whether the Doc holds a white-space run as it stands, by `held`'s one rule: else it holds one space."""
    return bool(held([{"kind": ("para",), "white": (run,)}])[0][1])


def _runs(u: dict) -> list[str]:
    """Each space token's run of a unit as the Doc holds it: a run `held` counts as written, any other one space."""
    n = sum(1 for t in u["tokens"] if t[0] == " ")
    white = list(u.get("white", ()))
    return [w if _counts(w) else " " for w in white] if len(white) == n else [" "] * n


def _with_runs(u: dict, runs: list[str]) -> list[tuple]:
    """A unit's tokens with each space token spelled by its run: the characters a request writes. A `<br>` the
    reading drops between two words, which a request would write as one word (an item's or a cell's words then read
    otherwise, a false exit 3) and Google's import as a hard break or two paragraphs (the live run's W8: a hard break
    in a cell exports as a raw U+000B), is the whole replace (W8)."""
    if re.search(r"(?i)<br\s*/?>", "".join(u.get("src") or ())) and \
            not any(re.search(r"(?i)<br", t[0]) for t in u["tokens"]):
        raise Whole("W8", "a hard break in a unit")
    it = iter(runs)  # a space inside one span takes its style and link, as Google's import gives it, in place and in
    # a block's rewrite alike (`_import_spaces`)
    return [(next(it, " "), s, link) if t == " " else (t, s, link) for t, s, link in _import_spaces(u)]


def _merged_runs(e: dict | None, b: dict | None, a: dict) -> list[str]:
    """The runs a changed unit's spaces are written with: the file's, but where the file kept a space as it was
    (the same run in its last text `b` and in `a`, outside the words it changed) and the Doc's unit `e` holds another
    run there, the Doc's. So a tab or a non-breaking space a person typed in the Doc, which the carry reads as a
    space and the file keeps as one, stays where the file's change does not reach; where it does, the file's text
    is written. Both rest on R5's carry folding the Doc's white space into a space (tests/test_writer.py
    KnownGapDocWhite): the carry sees no change of the Doc there, so neither side's change meets the other's and no
    conflict is found; R7's same-reading rule is not what decides it. White space first or last in the unit is kept
    by `_doc_edges`."""
    ra = _runs(a)
    if e is None or b is None:
        return ra
    rb, rd = _runs(b), _runs(e)

    def spaces(u):
        out, n = {}, 0
        for k, t in enumerate(u["tokens"]):
            if t[0] == " ":
                out[k], n = n, n + 1
        return out

    sa, sb, sd = spaces(a), spaces(b), spaces(e)
    ta, tb, td = ([t[0] for t in u["tokens"]] for u in (a, b, e))
    to_doc = {}
    for x, y, size in difflib.SequenceMatcher(None, tb, td, autojunk=False).get_matching_blocks():
        to_doc.update((x + n, y + n) for n in range(size))
    out = list(ra)
    for x, y, size in difflib.SequenceMatcher(None, tb, ta, autojunk=False).get_matching_blocks():
        for n in range(size):
            kb, ka = x + n, y + n
            if kb in sb and kb in to_doc and to_doc[kb] in sd and rb[sb[kb]] == ra[sa[ka]]:
                out[sa[ka]] = rd[sd[to_doc[kb]]]
    return out


# White space a request writes as it stands: a space, and a tab and a non-breaking space, which Google keeps in a line
# (TX-002, TX-005, EN-001 raw; and by insertText, the live run's D1 (b)), and U+2003, which D1 (c) and (d) put in by
# insertText and Google kept. The live run's D1 (a) shows Google's import folds none of the other white space the
# reading folds (U+0085, U+2028, U+2029, U+2000 to U+200A, U+202F, U+205F, U+3000, U+1680: each kept as it stands;
# a form feed dropped), so a change of one stays a change of the Doc (`held`); none of them but U+2003 was sent by
# insertText, so the words that hold one are written by the announced whole replace.
WRITTEN_WHITE = frozenset(" \t\u00a0\u2003")


def _white_written(chars) -> None:
    for c in chars:
        if c.isspace() and c not in WRITTEN_WHITE and c != "\n":
            raise Whole("unproven", f"U+{ord(c):04X} in the white space written, a space no recorded case shows "
                                    f"Google keeping")


def _code(plan: _Plan, du: dict, lines: list[str]) -> None:
    """A code block's lines rewritten between its two marks (R6, the code row: CB-001 raw D01, D03, D14; CB-013 raw
    D05; pilot 3): each line's words changed in place, a new line by a newline at the last line's end, lines past
    the new end deleted with the break before them, so a block that loses its first line is written line by line."""
    paras = du["paras"]
    closing = paras[-1] if len(paras) > 1 and _plain(paras[-1]["chars"]).startswith(CODE_MARK) else None
    body = paras[:-1] if closing is not None else paras
    if closing is None:  # a heading in the closing mark's paragraph (CB-351) is no matter: no request below
        raise Whole("W2", "a code block whose closing mark shares its paragraph")  # reaches that paragraph
    old = [_plain(p["chars"]) for p in body]
    old[0] = old[0][1:]
    if any("\x0b" in x for x in old) or any("\n" in x for x in lines):
        raise Whole("unproven", "a line break inside a code line")
    unwritable("".join(x for k, x in enumerate(lines) if k >= len(old) or x != old[k]))
    reqs: list[dict] = []
    n = min(len(old), len(lines))
    if len(lines) > len(old):  # new lines after the last: one newline and the line each (pilot 3)
        last = body[len(old) - 1]
        text = "".join("\n" + x for x in lines[len(old):])
        reqs.append({"insertText": {"location": {"index": last["end"] - 1}, "text": text}})
    elif len(lines) < len(old):  # lines past the new end deleted, each with the break before it (CB-013 raw D05)
        if not lines:
            raise Whole("W2", "a code block emptied")
        reqs.append({"deleteContentRange": {"range": {"startIndex": body[n - 1]["end"] - 1,
                                                      "endIndex": body[-1]["end"] - 1}}})
    for k in reversed(range(n)):
        if old[k] == lines[k]:
            continue
        p = body[k]
        lead = 1 if k == 0 else 0
        o, w = _units16(old[k]), _units16(lines[k])
        i, j = _common(o, w)
        at = p["start"] + lead + i
        if len(o) - j > i:
            reqs.append({"deleteContentRange": {"range": {"startIndex": at,
                                                          "endIndex": p["start"] + lead + len(o) - j}}})
        if len(w) - j > i:
            reqs.append({"insertText": {"location": {"index": at}, "text": "".join(w[i:len(w) - j]).encode(
                "utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass")}})  # whole characters, not units
    plan.add(paras[0]["start"], reqs)


def _new_units(plan: _Plan, k: int, e: dict | None, du: dict | None, new: list[dict], following: dict | None,
               cfg: dict, held_new: list | None = None, held_before: tuple | None = None,
               nxt: dict | None = None, unit_before: dict | None = None) -> None:
    """Units the file added, written after the Doc's unit `du` (R6's rows for a new paragraph, item, heading): one
    insert of their text at the end of `du`'s last paragraph, white space as the file has it, then each new
    paragraph's kind and styles. `held_new` is what the file's new units hold beyond their words (`held`), and
    `held_before` the file's unit before them: a new item the file puts in a list of another bullet, or after a blank
    line, which the insert would write as an item of the list before it with none, is the whole replace; so is a new
    unit with a tab or a non-breaking space at its start or end (`held`'s edges). `nxt` is the Doc's unit after
    `du`, where the file's next unit is it: new paragraphs after a block or first in the Doc go before it
    (`_new_before`). A new code block, rule or quote alone goes in its literal form (`_new_literal`), after
    `unit_before`, the file's unit that `du` stands for."""
    held_new = held_new or [((), (), (), ())] * len(new)
    plan.added[k] = [reading(a) for a in new]
    _not_a_footnote(du, "beside new units")
    if (du is None or du["kind"] not in ("para", "item") or du["paras"][-1]["quote"] or du["paras"][-1]["objects"]) \
            and nxt is not None and all(a["kind"][0] == "para" and not a["kind"][3] for a in new):
        return _new_before(plan, k, nxt, new, held_new)
    if du is None:
        raise Whole("W2", "a unit first in the Doc")
    if len(new) == 1 and literal_lines(new[0]) is not None:
        return _new_literal(plan, k, du, new[0], held_new[0], unit_before)
    for a in new:
        kind = a["kind"][0]
        if kind in ("code", "rule") or (kind in ("para", "item", "heading") and a["kind"][3]):
            raise Whole("new_block", "a code block" if kind == "code" else "a rule" if kind == "rule" else "a quote")
        if kind == "row":
            raise Whole("W5", "a table or a row added")
        if kind in ("html", "front"):
            raise Whole("W2", f"a new {kind} unit")
        if re.search(r"(?<!\\)\[\^", "".join(a["src"])):
            raise Whole("footnote", "a new footnote")
    if du["kind"] not in ("para", "heading", "item"):
        raise Whole("W2", f"a new unit after a {du['kind']}")
    split = e is not None and e["kind"][:1] == ("item",) and e["kind"][2] == "ticked" and \
        any(a["kind"][0] == "item" for a in new[:-1])
    if split and (any(a["kind"][0] != "item" for a in new[:-1]) or new[-1]["kind"][0] not in ("item", "para")):
        # one insert of two newlines or more at a ticked box's end gives every new item but the last a real tick
        # (the fourth live run's G1 gdoc 1, both runs); one newline, the new item none (TL-003 D03, pilots 12, 13).
        # So each new item goes in by an insert of its own, one newline and its words at the box's end, the last
        # first (below), as the fifth live run measured it (K1 and K4, both runs: 2, 3 and 8 at once, between two
        # ticked boxes, at a list's end, each new one open, every tick kept); new items, and a paragraph after them
        # at most, each piece one newline and its words, no heading, which needs two newlines
        raise Whole("model", "two units or more put in after a ticked box, an item not last among them, which Google "
                             "ticks")
    anchor = du["paras"][-1]
    if anchor["quote"] or anchor["objects"] or anchor["level"]:
        raise Whole("W2", "a new unit after a quote, a nested item or an image")
    prev = {"para": "para", "heading": "heading", "item": "item"}[du["kind"]]
    prev_list = anchor["list"]
    family = held_before[0][1] if held_before and held_before[0][:1] == ("item",) else None
    doc_family = plan.held[k][0][1] if plan.held[k][0][:1] == ("item",) else None
    expected = []
    at = anchor["end"] - 1
    text: list[str] = []  # UTF-16 units of the one insert
    fix: list[tuple] = []  # (offset of the new paragraph's text, its characters, its unit, how)
    opened = None  # the entry of `fix` whose createParagraphBullets opened the list the items after it join
    for a, h in zip(new, held_new):
        ak = a["kind"]
        heading = ak[0] == "heading"
        runs = _runs(a)
        words = _chars_of(_with_runs(a, runs), heading)
        unwritable(_plain(words))
        _white_written(_plain(words))
        if h[3:4] != ((),):  # white space at its start or end, which no insert is measured writing (b2-live.txt, D1)
            raise Whole("held", _held_differs(h, h[:3] + ((),)))
        extras: tuple = ()
        if ak[0] == "item":
            if ak[1] == "ordered" and (prev != "item" or prev_list != "ordered" or ak[2]):
                # a new numbered item goes by the insert of its words after a numbered item of its list, Google
                # numbering it and those after it (the live run's W4: after the first, before the last and at the
                # end, of `1.`, of `5.` and of `1)`, both runs); a new numbered list, or a numbered box, unmeasured
                raise Whole("W4", "a new numbered item")
            if ak[4] > 1:
                raise Whole("W3", "a new nested item")
            want_list = "box" if ak[2] else "ordered" if ak[1] == "ordered" else "bullet"
            if ak[2] and ak[2] != "open":
                if cfg.get("tick") == "replace":
                    raise Whole("tick")
                words = [(u, frozenset(), None) for u in _units16(_literal(ak[2]))] + words
            preset = None
            if prev == "item":
                if prev_list != want_list:
                    raise Whole("W3", "a new item of another list than the item before it")
                # an item after one this insert's own list opened: that list's one createParagraphBullets takes it
                # too, as D5 (b) made a list of two and of three; a newline alone leaves it a paragraph
                how, sep = ("joined" if opened is not None else "item"), ["\n"]
            elif prev == "para":
                if following is not None and following["kind"] == "item":
                    raise Whole("W2", "a new list that would touch the list after it")
                preset = _bulleted(a)
                how, sep = "bullets", ["\n", "\n"]
            else:
                raise Whole("W2", "a new item after a heading")
            prev_list = want_list
            # What the insert makes: an item of the list before it, or of a list of its own (`*` or `-` by its
            # preset, or a box's none); never a number of its own, never after a blank line (LI-008 raw: the import
            # holds that one)
            mine = ("item", ("" if ak[2] else "-" if preset == DASH_PRESET else "*") if how == "bullets" else family,
                    None, False)
            if h[0] != mine:
                raise Whole("held", _held_differs(h, (mine,) + tuple(h[1:])))
            extras = ("item", mine[1] if how == "bullets" else doc_family, None, False)
            family, doc_family = mine[1], extras[1]
        elif ak[0] == "heading":
            if prev == "para":
                how, sep = "heading", ["\n", "\n"]
            elif prev == "heading":
                how, sep = "heading", ["\n"]
            else:
                raise Whole("W2", "a new heading after a list item")
        else:
            if prev == "para":
                how, sep = "para", ["\n", "\n"]
            elif prev == "item":
                if new.index(a) == len(new) - 1 and _beside(plan.doc, anchor["start"], anchor["end"])[1] == "text":
                    raise Whole("W2", "a new paragraph between an item and a paragraph it would join")
                how, sep = "unbullet", ["\n"]
            else:
                raise Whole("W2", "a new paragraph after a heading")
        if ak[0] != "item":
            family = doc_family = None
        opened = len(fix) if how == "bullets" else opened if how == "joined" else None
        expected.append((reading(a), (extras, tuple(r for r in runs if _counts(r)), (), ())))
        text += sep
        fix.append((len(text), words, a, how))
        text += [c[0] for c in words]
        prev = "item" if ak[0] == "item" else ak[0]
    # The styles each new paragraph would take from the character before the insert (R6, "Styles of new words")
    before = anchor["chars"][-1] if anchor["chars"] else None
    reqs = [{"insertText": {"location": {"index": at}, "text": _plain(text)}}]
    if split and any(how not in ("item", "unbullet") for _, _, _, how in fix):  # a piece of more than one newline
        raise Whole("model", "two units or more put in after a ticked box, an item not last among them, which Google "
                             "ticks")
    if split:  # one insert a unit, each a newline and its words at the ticked box's end, the last unit's first, so
        # each comes out as the one new item after a ticked box does, open; together they leave the text the one
        # insert would, so the styles and the paragraph's bullet taken off below go where they would
        reqs = [{"insertText": {"location": {"index": at}, "text": _plain(text[off - 1:off + len(words)])}}
                for off, words, _, _ in reversed(fix)]
    for n, (off, words, a, how) in enumerate(fix):
        start = at + off
        rng = {"startIndex": start, "endIndex": start + len(words) + 1}
        cleared = how in ("heading", "unbullet")  # a named style set clears a style all its words hold (pilot 3;
        # the live run's M3), as new words all hold the one they take
        if before is not None and not cleared and before[1] and any(before[1] - c[1] for c in words):
            raise Whole("W11", "new words after a style they must not take")
        if how == "heading":
            reqs.append({"updateParagraphStyle": {"range": rng, "paragraphStyle": {
                "namedStyleType": f"HEADING_{int(a['kind'][1][1:])}"}, "fields": "namedStyleType"}})
        elif how == "unbullet":
            reqs += [{"updateParagraphStyle": {"range": rng, "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                                               "fields": "namedStyleType"}},
                     {"deleteParagraphBullets": {"range": rng}}]
        elif how == "bullets":  # over its items and those that join it, one list (D5 (b): two and three items)
            last = n
            while last + 1 < len(fix) and fix[last + 1][3] == "joined":
                last += 1
            end = at + fix[last][0] + len(fix[last][1]) + 1
            reqs.append({"createParagraphBullets": {"range": {"startIndex": start, "endIndex": end},
                                                    "bulletPreset": _bulleted(a)}})
        reqs += _style_requests(start, words)
    plan.added[k] = expected
    plan.add(at, reqs)


def _new_literal(plan: _Plan, k: int, du: dict, a: dict, h: tuple, unit_before: dict | None) -> None:
    """A new code block, rule or quote in its literal form (`literal_lines`): one insert of a newline and its source
    lines at the end of the plain paragraph before it, nothing else sent, the lines taking that paragraph's style.
    Measured only so (pilot 9; the live run's W6, both runs: after a paragraph of one line with no style at its end,
    with an empty paragraph after it or last in the Doc, the export that paragraph and the lines joined by hard
    breaks, the model giving the same Doc and export), so anywhere else, and beside a change of that paragraph, no
    literal form is measured: `new_block`, which the block layer refuses. The closing check reads the literal as the
    file's paragraph and block (`read_literals`), and so does every later read (`_literal_at`)."""
    plan.literal = True
    what = {"code": "a code block", "rule": "a rule"}.get(a["kind"][0], "a quote")

    def no(where: str):
        raise Whole("new_block", f"{what} {where}")

    p = du["paras"][0]
    if du["kind"] != "para" or du.get("literal") or len(du["paras"]) != 1 or p["named"] != "NORMAL_TEXT" or \
            p["list"] or p["quote"] or p["objects"] or p["level"] or not p["chars"] or \
            plan.expect[k][0][0] != ("para", "", "", 0, 0) or \
            "\x0b" in _plain(p["chars"]) or BREAK in texts(plan.expect[k][0][1]):  # a hard break: lines of its own
        no("after a unit other than a plain paragraph of one line")
    if unit_before is None or unit_before["kind"] != ("para", "", "", 0, 0) or \
            reading(unit_before) != plan.expect[k][0]:
        no("after a paragraph the gdoc does not hold as the md does")
    if k in plan.edits:
        no("beside a change of the paragraph before it")
    if p["chars"][-1][1] or p["chars"][-1][2]:
        no("after a style or a link, which its lines would take")
    body_end = max((x.get("endIndex", 0) for x in plan.doc.get("body", {}).get("content", [])), default=0)
    # "" from `_beside` is the body's end only where the paragraph is last; else a unit it does not read, a table
    if _beside(plan.doc, p["start"], p["end"])[1] != "empty" and p["end"] < body_end:
        no("before a unit with no empty paragraph between")
    text = "\n" + "\n".join(literal_lines(a))
    unwritable(text.replace("\n", ""))
    plan.added[k] = [(reading(a), h)]
    plan.add(p["end"] - 1, [{"insertText": {"location": {"index": p["end"] - 1}, "text": text}}])


def _new_before(plan: _Plan, k: int, nxt: dict, new: list[dict], held_new: list) -> None:
    """New paragraphs after a heading, a code block, a table, a quote, a rule or an image, or first in the Doc: one
    insert of their words, each with the empty paragraph Google's import puts after it, at the start of the Doc's
    next unit, a plain paragraph, which the insert leaves after them as it was (the live run's W2, both runs, after
    each of these and first in the Doc: the Doc and the export as the model gives them). The new words take the style
    of that paragraph's first character but its link (M3), so a style there they must not take is the whole replace
    (W11); a next unit of another kind, or one the file changes or deletes, is the whole replace (W2). Before the
    footer's heading label (PT-059, `_label_next`), the one recipe there, which the live run's stage 9 measures:
    where an empty paragraph stands right above the label, as after a table, a quote or a rule once the old label
    was made the heading, the new paragraphs go in at that empty paragraph's start, after a newline, each followed by
    an empty one, the last by that one, so the gdoc is laid out as before the old label; else at the label's start,
    as above, and `updateParagraphStyle` NORMAL_TEXT over them, which the insert gave the label's heading."""
    p = nxt["paras"][0]
    _not_a_footnote(nxt, "beside new units")
    label = plan is not None and not p.get("mark") and _label_next(nxt, plan.doc)
    if not label and (nxt["kind"] != "para" or p["quote"] or p["objects"] or p["list"] or
                      p["named"] != "NORMAL_TEXT" or not p["chars"] or p["chars"][0][0] == CODE_MARK or
                      p.get("mark")):  # `mark`: the mark stands before it
        raise Whole("W2", "a new paragraph after a block, before a unit that is no plain paragraph")
    plan.before_next.add(k + 1)
    expected, text, fix = [], [], []
    for a, h in zip(new, held_new):
        runs = _runs(a)
        words = _chars_of(_with_runs(a, runs), False)
        unwritable(_plain(words))
        _white_written(_plain(words))
        if h[3:4] != ((),):  # white space at its start or end, which no insert is measured writing (D6)
            raise Whole("held", _held_differs(h, h[:3] + ((),)))
        if p["chars"][0][1] and any(p["chars"][0][1] - c[1] for c in words):
            raise Whole("W11", "new words before a style they must not take")
        expected.append((reading(a), ((), tuple(r for r in runs if _counts(r)), (), ())))
        fix.append((len(text), words))
        text += [c[0] for c in words] + ["\n", "\n"]
    empty = label and next((q for q in _body_paras(plan.doc) if q["end"] == p["start"] and not q["chars"]), None)
    if empty:  # at the start of the empty paragraph above the heading label, a newline first, so the gdoc is laid
        # out as before the old label: empty, the new paragraph, empty, the label (PT-059)
        p, text, fix = empty, ["\n"] + text[:-1], [(off + 1, words) for off, words in fix]
    at = p["start"]
    reqs = [{"insertText": {"location": {"index": at}, "text": _plain(text)}}]
    if label and not empty:  # the new paragraphs took the label's heading (PT-059)
        reqs.append({"updateParagraphStyle": {"range": {"startIndex": at, "endIndex": at + len(text)},
                                              "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                                              "fields": "namedStyleType"}})
    for off, words in fix:
        reqs += _style_requests(at + off, words)
    plan.added[k] = expected
    plan.add(at, reqs)


def _label_next(du: dict | None, doc: dict) -> bool:
    """Whether a unit of the Doc's is the footer's heading label (PT-059): a heading of level 1 to 5 outside a table,
    its words FOOTER_LABEL, and the footer's three items the next paragraphs of words after it, the first opening
    with the mark; a heading of those words in the body is none, and gets no recipe of the label's."""
    if du is None or du["kind"] != "heading":
        return False
    p = du["paras"][0]
    if not (p["cell"] is None and p["named"] in ("HEADING_1", "HEADING_2", "HEADING_3", "HEADING_4", "HEADING_5") and
            "".join(c[0] for c in p["chars"]).strip() == FOOTER_LABEL):
        return False
    items = [q for q in _body_paras(doc) if q["start"] >= p["end"] and q["chars"]][:3]
    return len(items) == 3 and all(q["list"] for q in items) and \
        "".join(c[0] for c in items[0]["chars"]).startswith(FOOTER_MARK.rstrip())


def _not_a_footnote(du: dict | None, how: str) -> None:
    """A footnote's text, a unit of the Doc's outside its body (`doc_units`), is written by no request, nor is a
    unit that holds a footnote's mark deleted: its text would go with it."""
    if du is not None and du["paras"][0].get("footnote"):
        raise Whole("footnote", f"a footnote's text {how}")
    if du is not None and how == "deleted" and any("footnoteReference" in q["objects"] for q in du["paras"]):
        raise Whole("footnote", "a unit that holds a footnote's mark deleted")


def _breaks_kept(plan: _Plan, D: list) -> None:
    """Raises Whole for a delete of `_delete`'s that ends where a code block or a table the file keeps starts, so it
    would take the break right before it: Google refuses that before a code block's mark (HTTP 400, "Cannot delete the
    requested range": the live run's E1 CB-001 F12, both runs, a paragraph and the empty one after it; CB-024, CB-391
    raw D23), and before a table by its reference of DeleteContentRangeRequest, not measured. The block's rewrite
    leaves that break. A code block deleted in the same batch is gone by then, the later place sent first."""
    for k, du in enumerate(D):
        p = du["paras"][0]
        if du["kind"] in ("code", "row") and plan.edits.get(k, ()) is not None and \
                (p["cell"][0] if p["cell"] is not None else p["start"]) in plan.stops:
            raise Whole("W2", "a unit deleted with the break right before a code block or a table, which Google "
                              "refuses to delete")


def _inside_one_list(doc: dict, first: dict, end: dict) -> bool:
    """Whether the paragraphs from `first` to `end`, an item the file deleted, stand inside one list: the paragraph
    right before them and the one right after them items, and all of them of one list id, one kind, a box or a bullet,
    at the first level. Then deleting them joins nothing the export kept apart, and a tick on either side stays on its
    own item (`_delete`, PT-066 step 4; the fifth live run's K2, both runs: one, two and three side by side, ticked
    above, below and both, a list of no box, styled words, a task moved; K4's real edits); two lists, a numbered one,
    or a nested item on either side, are kept as the guard before it keeps them."""
    paras: list[dict] = []
    _doc_paras(doc.get("body", {}).get("content", []), doc.get("lists", {}), paras)
    body = [p for p in paras if p["cell"] is None]
    k = next((n for n, p in enumerate(body) if p["start"] == first["start"]), None)
    j = next((n for n, p in enumerate(body) if p["end"] == end["end"]), None)
    if k is None or j is None or k == 0 or j + 1 >= len(body):
        return False
    run = body[k - 1:j + 2]
    ids = {(p["bullet"] or {}).get("listId") for p in run}
    return len(ids) == 1 and None not in ids and all(p["list"] == run[0]["list"] in ("box", "bullet") and
                                                     not p["level"] for p in run)


def _delete(plan: _Plan, k: int, du: dict, body_end: int) -> None:
    """A unit the file deleted (R6, the delete row): its paragraphs with their breaks; a code block with both its
    marks."""
    plan.edits[k] = None
    _not_a_footnote(du, "deleted")
    if du["kind"] == "row":  # (TB-001, TB-558 raw D37, the live run's W5, both runs)
        start, r, _ = du["paras"][0]["cell"]
        if r == 0:
            raise Whole("W5", "a table's header row deleted")
        if any({"rowSpan", "columnSpan"} & _names(own) for (s, _), (own, _) in plan.looks.items() if s == start):
            raise Whole("W5", "a row deleted from a table with merged cells")
        return plan.add(du["paras"][0]["start"], [{"deleteTableRow": {"tableCellLocation": {
            "tableStartLocation": {"index": start}, "rowIndex": r, "columnIndex": 0}}}])
    first, end = du["paras"][0], du["paras"][-1]
    if end["end"] >= body_end:
        raise Whole("W2", "the Doc's last paragraph deleted, a range to the body's end")
    if du["kind"] == "code" and len(end["chars"]) > 1:
        raise Whole("W2", "a code block whose closing mark shares its paragraph")
    if first.get("mark"):  # no measured delete; one to the heading's end would join the mark to the next paragraph
        raise Whole("W2", "a heading that shares a code block's closing mark deleted")  # CB-351
    before, after = _beside(plan.doc, first["start"], end["end"])
    if du["kind"] == "code" and after == "own":
        raise Whole("W2", "a code block deleted with a code block or a heading right after it")  # CB-024 raw D23
    if before == after and before in ("text", "list"):
        if du["kind"] != "item" or not _inside_one_list(plan.doc, first, end):  # inside one list: K2, K4, both runs
            raise Whole("W2", "a unit deleted between two paragraphs or items it kept apart")
    if du["kind"] in ("para", "heading", "rule") and _beside(plan.doc, first["start"], end["end"], True) == \
            ("list", "list"):  # `held` reads the two lists apart now; after the delete the export shows them as one
        raise Whole("W2", "a unit deleted between two lists, which the export would then show as one")
    stop = end["end"]
    if before == "" and after == "empty":  # the body's first unit: the empty paragraphs after it go with it, else the
        paras: list[dict] = []  # first of them is left first in the Doc, which the export joins to the next unit
        _doc_paras(plan.doc.get("body", {}).get("content", []), plan.doc.get("lists", {}), paras)
        body = [q for q in paras if q["cell"] is None]
        n = next(n for n, q in enumerate(body) if q["start"] == stop)
        # never past a table, which `body` leaves out: what stands after one is not beside this unit
        while n < len(body) and body[n]["start"] == stop and _group(body[n]) == "empty" and \
                body[n]["end"] < body_end:
            stop, n = body[n]["end"], n + 1
    plan.stops.add(stop)
    plan.add(first["start"], [{"deleteContentRange": {"range": {"startIndex": first["start"], "endIndex": stop}}}])


_LIST_MARK = re.compile(r"^[ \t>]*(?:([-*+])|(\d+)([.)]))")


# A code block's language as Google's import gives it (the record's raw layer: every fenced block of a recorded file,
# its info string against the one Google's export of it shows; and the live run's D4, forty more on two Docs): two
# that give the same are no change of the Doc; one neither holds, or of more than 40 characters, is not known
# (`held`). tests/test_docmodel.py derives it from the record and the live run again (`code_languages`) and holds it
# equal.
CODE_LANGUAGE = {info: doc for doc, infos in (
    ("", ("", "123", "cs", "diff", "dockerfile", "lang=python", "makefile", "markdown", "math", "md", "mermaid",
          "nosuchlang", "objective-c", "plaintext", "powershell", "py\\thon &amp; <b>", "py`th`on",
          'python title="example.py" {1,3}', "python,linenos", "python:app.py", "rb", "ruby", "scala", "text",
          "toml", "yaml", "yml", "{.python .numberLines}", "\u043f\u0438\u0442\u043e\u043d",
          # the live run's D4: of its forty, all but `dart` and `protobuf`
          "asm", "clojure", "cobol", "coffeescript", "delphi", "elixir", "erlang", "fortran", "fsharp", "graphql",
          "groovy", "haskell", "ini", "jsx", "julia", "latex", "less", "lisp", "lua", "matlab", "nginx", "nim", "objc",
          "ocaml", "pascal", "perl", "r", "sass", "scheme", "scss", "terraform", "tex", "tsx", "vb", "verilog", "vhdl",
          "vim", "zig")),
    ("dart", ("dart",)), ("proto", ("protobuf",)),
    ("c", ("c", "c++", "cpp")), ("c#", ("c#", "csharp")), ("css", ("css",)), ("go", ("go",)), ("html", ("html",)),
    ("java", ("java",)), ("js", ("javascript", "js")), ("json", ("json",)), ("kotlin", ("kotlin",)),
    ("php", ("php",)), ("py", ("PYTHON", "Python", "py", "python")), ("rust", ("rust",)),
    ("sh", ("bash", "sh", "shell", "zsh")), ("sql", ("sql",)), ("swift", ("swift",)), ("ts", ("ts", "typescript")),
    ("xml", ("xml",))) for info in infos}


def held(us: list[dict]) -> list[tuple]:
    """What the Doc holds of each unit beyond its reading, each shown by Google's export of the file as written
    differing with it in the raw layer: a code block's language as Google names it (CB-001 raw: `python` is "```py";
    CODE_LANGUAGE), a table's alignment (TB-002 raw: ":---:"; none is left, CB-346 raw: `---` is ":----"), a list's
    bullet character and a number's delimiter
    (LI-004 raw `*`, LI-001 `-`, LI-006 `1)`), the number an ordered list starts at (LI-007 raw: `5.`), a blank line
    between two items of a list (LI-008 raw: an empty line in the list), an image's address, whose picture the Doc
    holds (IM-001 raw; IM-003 raw, one Google could not fetch, is text), the front matter, which Google's import
    reads as markdown (FM-001 raw: a rule and a heading), and white space the reading folds into one space: a tab
    (TX-002 raw: kept), a non-breaking space (TX-005, EN-001 raw: kept), two spaces (HT-004 raw: `word <!-- a comment
    inside --> and` is "word  and"), a vertical tab (LE-589 raw: a line break), and every other run but one plain
    space or a line break with spaces around it (a soft break), which no case shows Google folding (the live run's
    D1 (a): its import keeps U+0085, U+2028, U+2029, U+2000 to U+200A, U+202F, U+205F, U+3000 and U+1680 each as it
    stands, and a tab beside a line break; it drops a form feed, which R9 refuses first). The writer writes
    each run `held` counts as the file has it, and the closing check compares all of this. What the export gives
    alike for both forms is no change of the Doc: a link's title (EN-006 raw: dropped), emphasis spelled `_` or `*`
    (EM-002 raw: `*`), an escape or an entity (EN-002, EN-004 raw: `\\#` and `#` both `\\#`; EN-001 raw: `&amp;` is
    `&`), a box ticked `[X]` or `[x]` (TL-003 raw: `[x]`), a setext heading (HD-579 raw: `##`), a paragraph's line
    breaks and the spaces around them (PA-001, PA-004 raw: one line), a code span's line break too (CS-555 raw: one
    space; a break with an indent after it, sent as the file has it, is not measured: CS-001 F06's three spaces came
    of the two release 0.1.0 put before the break), spaces at a paragraph's end (PA-009, TX-537
    raw: dropped), a byte order mark first in the file (TX-009, TX-533 raw: dropped). A format character or another
    one a word holds is in the reading itself, so written as words are (`unwritable` names the ones no case
    shows). Last, the white space at a unit's start and end, which the reading drops (`_edges`)."""
    out, prev = [], None
    for u in us:
        src = "\n".join(u.get("src") or [])
        kind = u["kind"]
        spaces = tuple(w for w in u.get("white", ()) if w != " " and not ("\n" in w and set(w) <= {" ", "\n"}))
        images = tuple(re.findall(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)", src))
        extra: tuple = ()
        if kind[0] == "code":
            info = u.get("info") or ""
            extra = ("info", CODE_LANGUAGE[info] if info in CODE_LANGUAGE else ("not known", info))
        elif kind[0] == "front":  # as Google reads it: a rule, a heading, paragraphs (FM-001, FM-004 raw)
            inner = units(src + "\n", front_matter=False)[0]
            extra = ("front", tuple(reading(x) for x in inner), tuple(held(inner)))
        elif kind[0] == "row" and len(u.get("src") or []) > 1:
            # none is left: Google exports a column the file aligns none as `:----` (CB-346, CB-354 raw, 18 cases)
            extra = ("align", tuple("center" if c.startswith(":") and c.endswith(":") else "right" if c.endswith(":")
                                    else "left" for c in
                                    (x.strip() for x in u["src"][1].strip().strip("|").split("|"))))
        elif kind[0] == "item":
            m = _LIST_MARK.match(u["src"][0]) if u.get("src") else None
            own = (m.group(1) or m.group(3)) if m else ""
            family = _exported_mark(kind, own)  # a box is `- [ ]` to the export, whatever the file's character
            level = prev is not None and prev[0]["kind"][0] == "item" and prev[0]["kind"][4] == kind[4]
            same = level and prev[1] == family
            gap = level and u["map"][0] > prev[0]["map"][1]
            loose = same and gap
            start = int(m.group(2)) if m and m.group(2) and not same else None
            extra = ("item", "" if kind[2] else family, start, loose)
            if gap and not same and prev[2] == own:
                # a blank line between a bullet and a box of one character of the file's, `* a` and `* [ ] b`, which
                # the export writes with two characters: Google's import keeps it, an empty paragraph between the
                # two that the export writes as an indented blank line, for `*`, `+` and `1.` before a box and a box
                # before `*` (the live run's D8 (a), both runs), and the whole replace writes it in and takes it out
                # (D8b, every file, both runs, the second sync quiet); no request was measured writing it, so `held`
                # holds it and a change of it alone is the announced whole replace (the twelfth repair). The
                # export's two characters read as two lists, so the Doc's reading never holds it (`_Plan.expected`
                # drops it)
                extra += ("apart",)
            prev = (u, family, own)
        else:
            prev = None
        out.append((extra, spaces, images, _edges(u)))
    return out


def _exported_mark(kind: tuple, family: str) -> str:
    """The list character or delimiter an item's line starts with in Google's export, which `held`'s blank line
    between two items reads: the file's, but a box's `-`, since the export writes every box `- [ ]` (825 of the
    record's 825 exported boxes). Read from the file's character instead, a box after a `-` item, or one the file
    writes `* [ ]`, read otherwise in the file than in the Doc (PT-066 step 3, the eleventh repair)."""
    return "-" if kind[2] else family


def _edge_counts(run: str) -> str:
    """An edge run as `held` counts it: none where it is plain spaces alone, which Google's import drops from a file
    (PA-004, HD-009 raw: an indented line; PA-009, TX-537 raw: spaces at a paragraph's end), so they are no change of
    the Doc; the Doc's own are kept by the write all the same (`_doc_edges`)."""
    return run if run.strip(" ") else ""


def _edges(u: dict) -> tuple:
    """The white space a unit's text holds at its start and at its end, which the reading drops: a non-breaking space
    or a tab a person typed first or last in a Doc paragraph, heading, item, cell or quote, which Google's export
    writes as it stands (HT-530, HT-010, PA-569 raw: a Doc's leading space, spaces, U+00A0). Read off the unit's first
    and last lines, after the marker the export writes and the one space after it (`> `, `* `, `- [ ] `, `# `, `| `);
    a table row's by cell. () where none counts (`_edge_counts`)."""
    kind, src = u["kind"], u.get("src") or []
    if kind[0] not in ("para", "heading", "item", "row") or not src:
        return ()
    if kind[0] == "row":
        line = re.sub(r"^[ \t>]*\|?", "", src[0]).rstrip()  # the row's cells, between its outer pipes
        line = line[:-1] if re.search(r"(?<!\\)\|$", line) else line
        pairs = []
        for cell in re.split(r"(?<!\\)\|", line):
            lead = re.match(r"\s*", cell).group(0)
            trail = re.search(r"\s*$", cell[len(lead):]).group(0)
            pairs.append((_edge_counts(lead[1:] if lead[:1] == " " else lead),
                          _edge_counts(trail[:-1] if trail[-1:] == " " else trail)))
        return tuple(pairs) if any(a or b for a, b in pairs) else ()
    first = src[0]
    marker = {"item": r"^[ \t>]*(?:[-*+]|\d+[.)])[ \t]?" + (r"\[[ xX-]\][ \t]?" if kind[2] else ""),
              "heading": r"^[ \t>]*#{1,6}(?:[ \t]|$)"}.get(kind[0])
    m = re.match(marker, first) if marker else None
    rest = first[m.end():] if m else re.sub(r"^(?:[ \t]*>[ ]?)*", "", first)
    lead = re.match(r"\s*", rest).group(0)
    trail = re.search(r"\s*$", src[-1]).group(0) if (len(src) > 1 or lead != rest) else ""
    if kind[0] == "heading" and not m and len(src) > 1:  # a heading underlined by `=` or `-`: its words' last line
        trail = re.search(r"\s*$", src[-2]).group(0)
    edges = (_edge_counts(lead), _edge_counts(trail))
    return (edges,) if any(edges) else ()


def _held_differs(a: tuple, b: tuple) -> str:
    """What of the Doc's own a unit changed, in words, for the announcement."""
    if a[2] != b[2]:
        return "an image's address"
    if a[1] != b[1]:
        return "white space the reading folds: a tab, a non-breaking space, a run of spaces"
    if a[3:] != b[3:]:
        return "white space at a unit's start or end: a tab, a non-breaking space"
    names = {"info": "a code block's language", "align": "a table's alignment",
             "front": "the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading)"}
    if a[0][:1] == ("item",) and b[0][:1] == ("item",):
        return "a list's bullet or number" if a[0][1:3] != b[0][1:3] else "a blank line between two items"
    return names.get((a[0] or b[0] or ("",))[0], "how the Doc shows the unit")


def _heads(us: list[dict]) -> list[int]:
    """Which of some table rows are a header, by its second line, the `| --- |` one."""
    return [n for n, u in enumerate(us) if len(u.get("src") or []) > 1]


def _row_ops(op: tuple, B: list, A: list) -> list[tuple]:
    """A change of units (an opcode) that holds another number of a table's rows after than before, cut into each row
    changed, put in or deleted and the units after the table, so that a row kept stays the row it is. As many rows as
    both sides have are paired, in order, by the most words in common; of ways alike, the first of the rows put in, or
    the last of those deleted."""
    tag, i1, i2, j1, j2 = op
    old, new = ([*itertools.takewhile(lambda u: u["kind"][0] == "row", us)] for us in (B[i1:i2], A[j1:j2]))
    kinds = [[u["kind"][0] == "row" for u in us] for us in (B[i1:i2], A[j1:j2])]
    inside = i1 and j1 and B[i1 - 1]["kind"][0] == "row" == A[j1 - 1]["kind"][0]
    head = [] if inside else [0]  # a run that opens with a table's header, or stands under it
    if tag == "equal" or kinds[0] == kinds[1] or not old + new or not _heads(old) == head == _heads(new):
        return [op]
    out = [("replace", i1, i1 + 1, j1, j1 + 1)] * len(head)
    i1, j1, old, new = i1 + len(head), j1 + len(head), old[len(head):], new[len(head):]
    n, m = len(old), len(new)
    flip = n > m
    words = [[collections.Counter(t[0] for t in u["tokens"] if t[0] != " " and "cell" not in t[1]) for u in us]
             for us in ((new, old) if flip else (old, new))]
    few, many = len(words[0]), len(words[1])
    if n * m > NEAR_MOVES:  # in order, the rest put in after them or deleted before
        pairs = [(x, x + many - few if flip else x) for x in range(few)]
    else:
        best = [[0] * (many + 1) for _ in range(few + 1)]
        score = lambda x, y: best[x][y] + (words[0][x] & words[1][y]).total()  # noqa: E731
        for x in range(few):
            for y in range(x, many - few + x + 1):
                best[x + 1][y + 1] = max(score(x, y), best[x + 1][y] if y > x else 0)
        pairs, x, y = [], few, many
        while x:
            if y > x and (best[x][y - 1] == best[x][y] if not flip else best[x][y] != score(x - 1, y - 1)):
                y -= 1
                continue
            x, y = x - 1, y - 1
            pairs.insert(0, (x, y))
    if flip:
        pairs = [(y, x) for x, y in pairs]
    x, y = i1, j1
    for px, py in [*((i1 + a, j1 + b) for a, b in pairs), (i1 + n, j1 + m)]:
        out += [("delete", x, px, y, y)] * (px > x) + [("insert", px, px, y, py)] * (py > y)
        if px < i1 + n and py < j1 + m:
            out.append(("replace", px, px + 1, py, py + 1))
        x, y = px + 1, py + 1
    rest = (i1 + n, i2, j1 + m, j2)
    if rest[0] < i2 or rest[2] < j2:
        out.append(("replace" if rest[0] < i2 and rest[2] < j2 else "delete" if rest[0] < i2 else "insert", *rest))
    return out


EDGE_TICK = ("a code span that opens or ends with a backtick, which Google's export writes with no space inside its "
             "fence (CS-002 raw), so that the gdoc after any write would not read as the md")


def _edge_backtick(text: str) -> bool:
    """Whether a text holds a code span whose words open or end with a backtick, `` `` ` = _ `` ``: Google's export
    writes a span's fence right against its words (CS-002 raw, ``` ``alpha`tick`` ```), which then reads otherwise."""
    return any(ch.type == "code_inline" and (ch.content.startswith("`") or ch.content.endswith("`"))
               for t in md_parse(text) for ch in (t.children or ()))


def _ticks_kept(ops: list, B: list[dict], A: list[dict]) -> list | None:
    """The opcodes read the other way where they move a ticked box past open ones: a ticked task and the open tasks
    next to it that swapped places, which the matcher reads as the ticked one deleted and written again, its real tick
    then the tool's literal `[x] ` (pilot rows 6 and 10) though a person moved the open ones; read instead as the open
    ones moved, the ticked one kept, its tick with it. None where no run of the opcodes is such a move."""
    def ticked(u: dict) -> bool:
        return u["kind"][0] == "item" and u["kind"][2] == "ticked"

    def opened(us: list[dict]) -> bool:
        return bool(us) and all(u["kind"][0] == "item" and u["kind"][2] in ("open", "resolved") for u in us)

    out, n, moved = [], 0, False
    while n < len(ops):
        three = ops[n:n + 3]
        if len(three) == 3 and [o[0] for o in three] in (["delete", "equal", "insert"], ["insert", "equal", "delete"]):
            (t1, i1, i2, j1, j2), (_, e1, e2, f1, f2), (t3, k1, k2, l1, l2) = three
            if t1 == "delete" and i2 - i1 == 1 and l2 - l1 == 1 and ticked(B[i1]) and \
                    reading(B[i1]) == reading(A[l1]) and opened(B[e1:e2]):  # moved down past the open ones
                out += [("insert", i1, i1, j1, j1 + e2 - e1), ("equal", i1, i2, l1, l2), ("delete", e1, e2, l2, l2)]
                n, moved = n + 3, True
                continue
            if t1 == "insert" and j2 - j1 == 1 and k2 - k1 == 1 and ticked(B[k1]) and \
                    reading(B[k1]) == reading(A[j1]) and opened(B[e1:e2]):  # moved up past them
                out += [("delete", e1, e2, j1, j1), ("equal", k1, k2, j1, j2), ("insert", k2, k2, j2, j2 + e2 - e1)]
                n, moved = n + 3, True
                continue
        out.append(ops[n])
        n += 1
    return out if moved else None


class _Texts:
    """What `plan_b` reads of the two texts and the Doc, read once for the block layer's tries (`plan_blocks`)."""

    def __init__(self, doc: dict, export: str, before: str | _Apart, after: str | _Apart):
        self.B, self.A = _read_apart(before), _read_apart(after)
        self.rb, self.ra = [reading(u) for u in self.B], [reading(u) for u in self.A]
        self.hb, self.ha = held(self.B), held(self.A)
        # the body and the footer are read apart: no unit of one ever stands for a unit of the other, though an md
        # can hold a footer's words in its own text (FT-003), and the footer is a block of its own (PD-006). Matched
        # as one where that keeps the two apart, since of units that read the same, two rules say, it then takes the
        # last for the one kept, whose change the writer has the most proven requests for
        self.nb, self.na = nb, na = [len(us) - 4 * _ends_in_footer(us) for us in (self.B, self.A)]
        self.ops = matcher(self.rb, self.ra).get_opcodes()
        if any((i1 < nb or j1 < na) and (i2 > nb or j2 > na) and (tag != "equal" or nb - i1 != na - j1)
               for tag, i1, i2, j1, j2 in self.ops):
            self.ops = matcher(self.rb[:nb], self.ra[:na]).get_opcodes() + [
                (tag, i1 + nb, i2 + nb, j1 + na, j2 + na)
                for tag, i1, i2, j1, j2 in matcher(self.rb[nb:], self.ra[na:]).get_opcodes()]
        self.ops = [x for op in self.ops for x in _row_ops(op, self.B, self.A)]
        self.kept_ticks = _ticks_kept(self.ops, self.B, self.A)
        self.doc, self.export, self._placed = doc, export, None

    def edge_tick(self, js) -> bool:
        """Whether a unit of the md's `js` holds a code span edged by a backtick (`_edge_backtick`): the check after a
        write reads a unit it writes from the md, and one it leaves from the export, which misreads the same both
        times."""
        return any(_edge_backtick("\n".join(self.A[j]["src"])) for j in js if j < len(self.A))

    def placed(self) -> tuple:
        if self._placed is None:
            E, D = _literals_placed(*place_units(self.doc, self.export), self.B)
            pairs, _ = pair(self.B, E)
            self._placed = (E, D, pairs, {b: e for e, b in pairs.items()})
        return self._placed

    def held_differs(self, i: int, j: int) -> str | None:
        """What of the Doc's own the file changed in its unit `j`, read against the Doc's unit `i` of the same place,
        or None."""
        x, y = self.hb[i], self.ha[j]
        if self.B[i]["kind"][0] == self.A[j]["kind"][0] == "row" and _heads([self.B[i]]) != _heads([self.A[j]]):
            return "where a table starts: one table made two, or two made one"
        if x[0][:1] != y[0][:1] or x[0][:1] == ("align",) and len(x[0][1]) != len(y[0][1]):
            x, y = ((), *x[1:]), ((), *y[1:])  # a unit of another kind, a column added or deleted: the change of
            # kind or hole W5, which `_change` writes or names
        return _held_differs(x, y) if x != y and not _loose_lost(x, y, i, j, self.rb, self.ra) else None


def plan_b(doc: dict, export: str, before: str | _Apart, after: str | _Apart, cfg: dict, only: set | None = None,
           texts: _Texts | None = None) -> _Plan | None:
    """The requests that write the file's change from `before` (the Doc's text in the file's lines, footer and all)
    to `after` into the Doc of this `documents.get` and export; None when no unit's reading changed. Raises Whole
    where a change has no measured way. With `only`, the changes it writes, each `(i1, i2, j1, j2)` of
    `_changes_of`, the others left as they are in the Doc (the block layer's tries, `plan_blocks`)."""
    t = texts or _Texts(doc, export, before, after)
    if only is None and t.kept_ticks is not None:  # a ticked box the open tasks beside it moved past keeps its tick
        kept = copy.copy(t)
        kept.ops, kept.kept_ticks = t.kept_ticks, None
        try:
            return plan_b(doc, export, before, after, cfg, None, kept)
        except Whole:  # as the matcher read it: the ticked one moved, written again with the tool's literal
            pass
    B, A, rb, ra, ha, ops = t.B, t.A, t.rb, t.ra, t.ha, t.ops

    def mine(key: tuple) -> bool:
        return only is None or key in only

    for tag, i1, i2, j1, j2 in ops:  # a unit the file changed in what the Doc holds of it beyond its words
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            for n in range(i2 - i1):
                if not mine((i1, i2, j1, j2) if tag != "equal" else (i1 + n, i1 + n + 1, j1 + n, j1 + n + 1)):
                    continue
                if (what := t.held_differs(i1 + n, j1 + n)) is not None:
                    raise Whole("held", what)
    if rb == ra:
        return None
    if t.edge_tick(j for tag, i1, i2, j1, j2 in ops if tag != "equal" and mine((i1, i2, j1, j2))
                   for j in range(j1, j2)):
        raise Whole("unproven", EDGE_TICK)
    E, D, pairs, of = t.placed()
    body_end = max((el.get("endIndex", 0) for el in doc.get("body", {}).get("content", [])), default=0)
    plan = _Plan(E, doc)
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal" or not mine((i1, i2, j1, j2)):
            continue
        if tag == "replace" and i2 - i1 == j2 - j1:
            for n in range(i2 - i1):
                b, a = i1 + n, j1 + n
                if b not in of:
                    raise Whole("mapping", "a changed unit the Doc shows otherwise")
                if _cut(E, of[b], rb[b]):
                    raise Whole("mapping", "a changed unit the Doc holds in two or more")
                kb, ka = B[b]["kind"][0], A[a]["kind"][0]
                if D[of[b]].get("literal"):
                    _literal_words(plan, of[b], D[of[b]], B[b], A[a])
                    continue
                if {kb, ka} <= {"para", "heading", "item", "html"} or kb == ka:
                    _change(plan, of[b], E[of[b]], D[of[b]], A[a], cfg, B[b], ha[a])
                else:
                    raise Whole("new_block" if ka in ("code", "rule") else "W2", f"a {kb} made a {ka}")
            continue
        for b in range(i1, i2):
            if b not in of:
                raise Whole("mapping", "a deleted unit the Doc shows otherwise")
            if _cut(E, of[b], rb[b]):
                raise Whole("mapping", "a deleted unit the Doc holds in two or more")
            _literal_untouched(D[of[b]], "a delete of")
            if any(0 <= j < len(D) and D[j].get("literal") for j in (of[b] - 1, of[b] + 1)):
                _beside_literal(plan, of[b], D[of[b]])  # its range stands against the literal's paragraphs
                continue
            _delete(plan, of[b], D[of[b]], body_end)
        if j2 > j1 and i1 == i2 and i1 and B[i1 - 1]["kind"][0] == "row" and i1 - 1 in of and \
                all(u["kind"][0] == "row" for u in A[j1:j2]) and not _heads(A[j1:j2]):
            _new_rows(plan, D, of[i1 - 1], A[j1:j2], ha[j1:j2])
        elif j2 > j1:
            anchor = next((of[b] for b in range(i1 - 1, -1, -1) if b in of), None) if i1 else None
            after_anchor = 0 if anchor is None else anchor + 1
            since = next((b for b in range(i1 - 1, -1, -1) if b in of), -1)  # the file's unit the anchor stands for
            if i1 and i1 - 1 not in of and (after_anchor < len(E) and after_anchor not in pairs or
                                             _spaces_after(doc, D, anchor) or
                                             any(t[0].strip() for b in range(since + 1, i1) for t in B[b]["tokens"])):
                # the file's unit before them is none of the Doc's units, and the Doc holds a unit there that stands
                # for none of the file's (TX-586's heading, TL-005's list, CB-311's code block), a paragraph of
                # spaces (PA-569), or the file's unpaired words merged into the unit after them (HT-006's summary,
                # HT-013's CDATA): written after the unit before, they would stand before it
                raise Whole("W2", "new units after a unit of the file's that pairs with none of the Doc's")
            if anchor is not None and anchor in plan.edits and plan.edits[anchor] is None:
                raise Whole("W2", "a unit added beside one deleted")
            if (anchor is None or D[anchor]["kind"] != "item") and j2 < len(A) and \
                    A[j2 - 1]["kind"][0] == "item" == A[j2]["kind"][0]:  # whatever it deletes between the two
                raise Whole("W2", "a new list that would stand apart from the items after it")
            following = E[anchor + 1] if anchor is not None and anchor + 1 < len(E) else None
            n = -1 if anchor is None else anchor  # the Doc's unit after them, where it is the file's next unit
            nxt = D[n + 1] if n + 1 < len(D) and of.get(i2) == n + 1 and (anchor is not None or i1 == 0) else None
            after_lit = D[anchor].get("literal") if anchor is not None else None
            if after_lit == "joined" or nxt is not None and nxt.get("literal") == "block" or \
                    (after_lit or nxt is not None and nxt.get("literal")) and (
                        nxt is None or any(a["kind"] != ("para", "", "", 0, 0) for a in A[j1:j2])):
                raise Whole("W6", "a unit put in beside a block in its literal form, which was measured of a plain "
                                  "paragraph before its paragraph or after the block alone")
            if after_lit or nxt is not None and nxt.get("literal"):  # at the start of the paragraph after them, as
                plan.added[n] = [reading(a) for a in A[j1:j2]]  # E4's `units beside it` put them in, both runs
                _new_before(plan, n, nxt, A[j1:j2], ha[j1:j2])
                continue
            rows = plan.added.pop(n, [])  # put in right after the same unit, before these (`_new_rows`)
            _new_units(plan, n, None if anchor is None else E[anchor],
                       None if anchor is None else D[anchor], A[j1:j2],
                       {"kind": following["kind"][0]} if following else None, cfg, ha[j1:j2],
                       ha[j1 - 1] if j1 else None, nxt,
                       A[j1 - 1] if j1 and anchor is not None and of.get(i1 - 1) == anchor else None)
            plan.added[n] = rows + plan.added[n]
    gone = sorted(k for k, v in plan.edits.items() if v is None)
    for k0 in [k for k in gone if k - 1 not in gone]:  # units deleted side by side: the paragraphs around the run
        k1 = k0  # must stay apart as around each (J1: a heading and the code block after it, between two paragraphs)
        while k1 + 1 in gone:
            k1 += 1
        # units the file put in right before the run stand before it as a paragraph: the same join (c4 I and I2, a
        # heading and its code block replaced by a paragraph, which the export joined to the paragraph after them)
        if k1 > k0 and not any(plan.added.get(k) for k in range(k0, k1 + 1)):
            first, end = D[k0]["paras"][0]["start"], D[k1]["paras"][-1]["end"]
            before, after = _beside(plan.doc, first, end)
            inside = all(D[k]["kind"] == "item" for k in range(k0, k1 + 1)) and \
                _inside_one_list(plan.doc, D[k0]["paras"][0], D[k1]["paras"][-1])  # items of one list, as `_delete`
            if not inside and (before == after and before in ("text", "list") or
                               _beside(plan.doc, first, end, True) == ("list", "list")):
                raise Whole("W2", "units deleted side by side between two paragraphs or items they kept apart")
    _breaks_kept(plan, D)
    if plan.wordless():
        raise Whole("W2", "a unit with no words, or a line of none at its edge, which the Doc would not show")
    if any(k in plan.edits for k in plan.before_next):  # (`_new_before`: written before a unit kept as it was)
        raise Whole("W2", "new paragraphs before a unit the file changed or deleted")
    for k, h in enumerate(plan.held):  # a loose item deleted leaves the empty paragraph before it (LI-008), which
        # the item after it in its list then stands behind: the model shows it so, and so did Google (the live run's
        # D7 (b), `1. a\n\n1. b\n2. c` with `b` deleted, both runs: `c` behind two empty paragraphs, a loose list);
        # its blank line is then the Doc's whatever the file says, so the whole replace. Where the item and every
        # unit before it back to one that is no item all go, nothing added there, the empty paragraphs stand before
        # no item and the next one stands alone, tight: Google so in D7 (a) (`P.`, `a` and `b` deleted, `c` alone,
        # both runs), as the model and the closing check (`_Plan.expected`) have it
        if k in plan.edits and plan.edits[k] is None and h[0][:1] == ("item",) and h[0][3] and k + 1 < len(E) and \
                plan.edits.get(k + 1, ()) is not None and plan.held[k + 1][0][:1] == ("item",) and \
                E[k + 1]["kind"][4] == E[k]["kind"][4]:
            j = k - 1
            while j >= 0 and plan.edits.get(j, ()) is None and not plan.added.get(j):
                j -= 1
            if plan.added.get(j) or j >= 0 and E[j]["kind"][0] == "item":
                raise Whole("W2", "an item deleted from a list with a blank line before it, which the next item "
                                  "would take")
    if only is None:  # with `only`, the block layer does, over its whole batch
        _span_colors(doc, plan)
        _greens_mended(doc, plan)
    return plan


def _spaces_after(doc: dict, D: list, k: int | None) -> bool:
    """Whether a body paragraph of spaces, which `doc_units` reads as no unit, stands between the Doc's unit k (the
    body's start where None) and its next unit."""
    if k is not None and D[k]["paras"][0].get("footnote"):
        return False  # a footnote's text: its indexes are the footnote's own, and the body's units all stand before it
    start = D[k]["paras"][-1]["end"] if k is not None else 0
    end = next((u["paras"][0]["start"] for u in D[(k if k is not None else -1) + 1:] if not u["paras"][0].get(
        "footnote")), float("inf"))
    paras: list[dict] = []
    _doc_paras(doc.get("body", {}).get("content", []), doc.get("lists", {}), paras)
    return any(p["cell"] is None and start <= p["start"] < end and _plain(p["chars"]) for p in paras)


def _loose_lost(x: tuple, y: tuple, i: int, j: int, rb: list, ra: list) -> bool:
    """Whether an item kept lost only its blank line before it, the unit before it in the file changed or gone and
    no item now, so the delete written there leaves it so in the Doc: the live run's D7 (a), `P.`, `a` and `b`
    deleted before the loose `c`, left `c` a list of its own with no empty line, both runs, as the model and the
    closing check (`_Plan.expected`) have it. With an item before it, or a blank line gained, not measured: `held`'s
    change, the whole replace."""
    if x[0][:1] != ("item",) or y[0][:1] != ("item",) or x[0][:3] != y[0][:3] or x[0][4:] != y[0][4:] or \
            x[1:] != y[1:] or not x[0][3] or y[0][3]:
        return False
    return (i == 0 or j == 0 or rb[i - 1] != ra[j - 1]) and (j == 0 or ra[j - 1][0][0] != "item")


def _cut(E: list, k: int, was: tuple) -> bool:
    """Whether the Doc's unit k, paired with a unit of the file's that read `was`, is only part of it, the rest in a
    unit of the Doc's beside it that stands for none of the file's: one paragraph Google's import cut in two at a
    `<br>` (HT-557 raw). A change or a delete written to the one would leave the other (the fifth repair, item 5).
    The rest is any such neighbour, paired with a unit of the file's or not: where its words are the file's next
    unit's too, `pair` pairs the two, and the cut went unseen (the sixth repair, item 6)."""
    if reading(E[k]) == was:
        return False
    words = collections.Counter(t[0] for t in was[1] if t[0].strip())
    for j in (k - 1, k + 1):
        rest = collections.Counter(t[0] for t in reading(E[j])[1] if t[0].strip()) if 0 <= j < len(E) else None
        if rest and not rest - words:  # paired or not: a rest that reads as the file's next unit is paired with it
            return True
    return False


def _footer_link_as_doc(footer: list[str] | None, doc_footer: list[str] | None, link: str | None):
    """The footer to write, its last line, the Doc's own address, as the Doc's footer already holds it where that is
    a link to the same address with the address as its words: the tool writes the line bare, which Google's import
    makes a link, and the export then shows `[address](address)`, so read against the Doc's footer the bare line was a
    link taken off, hole W11, and every write of a Doc with a footer was the whole replace (the live run's M8, both
    measurements, both runs). R8: the footer is a unit like any other, written by R6 from its reading."""
    if not footer or not doc_footer or not link or footer[-1] != link:
        return footer
    toks = [t for u in units("* " + doc_footer[-1] + "\n")[0] for t in u["tokens"]]
    if toks and all(t[2] == link for t in toks) and "".join(t[0] for t in toks) == link:
        return footer[:-1] + [doc_footer[-1]]
    return footer


# ---- PD-006's block layer: a change the writer cannot write in place, by requests a measurement shows, is written by
# rewriting the smallest block that holds it, one list, one table, one code block or the run of paragraphs and
# headings it changed, in the batch with every change written in place; a block whose rewrite cannot be built, or
# whose requests are not all proven (`proven`), is a refusal: exit 3, nothing written, the state as it was
# (`Refusal`, `_refused_block`). The whole replace is reached by --replace (`_replace_b`), or in place of the refusal
# where `avoid_whole_replace` is false (`replace_instead`). Every recipe below is
# built offline on the model of a Doc (tests/test_writer.py `rule_block_rewrite`); the live run's stages 4 to 6 prove
# its shapes (tests/test_docmodel.py `stage_rule`). What the edit did not touch keeps what a person set on it, or the
# block is refused (`_formatting_lost`). A rewrite still loses what only the gdoc shows: the zero space and
# indent Google's import gives an empty paragraph between two blocks, where one stands inside the block; and, of a list
# whose bullets are made again, the `-` drawn as the preset's arrow, the list's id, and its bullets' own style.

BLOCK_REFUSED = "cannot yet write this change to the gdoc without risking the gdoc's other content"


class Refusal(Exception):
    """A change written neither in place nor by its block's rewrite (PD-006): the block, why it is not rewritten, and
    the Whole that says why the change is not written in place."""

    def __init__(self, block: str, reason: str, cause: Whole, footer: bool = False, detail: str = ""):
        super().__init__(f"{block}: {reason}")
        self.block, self.reason, self.cause, self.footer, self.detail = block, reason, cause, footer, detail


def _changes_of(t: _Texts) -> list[tuple]:
    """The file's changes as `plan_b` writes them, each `(i1, i2, j1, j2)`, units `i1:i2` of the Doc's text in the
    file's lines made the file's `j1:j2`: each opcode that is not equal, and each unit of an equal one whose reading
    stayed and whose `held` changed (a code block's language, a list's bullet)."""
    out = []
    for tag, i1, i2, j1, j2 in t.ops:
        if tag != "equal":
            out.append((i1, i2, j1, j2))
            continue
        out += [(i1 + n, i1 + n + 1, j1 + n, j1 + n + 1) for n in range(i2 - i1) if t.held_differs(i1 + n, j1 + n)]
    return out


UNIT_NAMES = {"para": "paragraph", "heading": "heading", "item": "list item", "code": "code block", "row": "table row",
              "rule": "rule", "html": "HTML block", "front": "front matter"}


def _block_name(us: list[dict], new: bool) -> str:
    """A block named for the refusal: what it holds and its first words."""
    if not us:
        return "a place between two units"
    kinds = {u["kind"][0] for u in us}
    tokens = us[0]["tokens"][:1] if us[0]["kind"][0] == "code" else us[0]["tokens"]  # a code block: its first line
    words = " ".join("".join(t[0] for t in tokens).split())[:40]
    first = f" from {words!r}" if words else ""
    what = "the new " if new else "the "
    if kinds == {"item"}:
        return f"{what}list of {len(us)} item{'s' if len(us) > 1 else ''}{first}"
    if kinds == {"row"}:
        return f"{what}table of {len(us)} row{'s' if len(us) > 1 else ''}{first}"
    if len(us) == 1:
        return f"{what}{UNIT_NAMES.get(us[0]['kind'][0], us[0]['kind'][0])}{first}"
    return f"{what}run of {len(us)} units{first}"


def _smallest_blocks(t: _Texts, all_changes: list[tuple], failed: list[tuple], nb: int, na: int) -> list[list[int]]:
    """The smallest blocks that hold the failed changes (PD-006): a change grown to every item of its list and every
    row of its table, joined with each change it touches, no unit the file left as it was between them, so a block
    never sits right against a change written in place; but never across the footer's first unit, `nb` of the Doc's
    and `na` of the file's: the footer is a block of its own. A heading the file left as it was is never inside one."""
    B = t.B
    blocks = [list(c) for c in failed]

    def units_of(x) -> tuple:
        return B[x[0]:x[1]], t.A[x[2]:x[3]]

    def in_a_table(x) -> bool:
        """Whether a change is of the rows of a table that stands: it reaches nothing beside the table."""
        old, new = units_of(x)
        return all(u["kind"][0] == "row" for u in old + new) and bool(old and new or not _heads(old + new))

    def touches(b, c) -> bool:
        for x, y in ((b, c), (c, b)):
            if in_a_table(x) and not any(u["kind"][0] == "row" for us in units_of(y) for u in us):
                return False
        return c[0] <= b[1] and b[0] <= c[1] and c[2] <= b[3] and b[2] <= c[3] and \
            (b[0] >= nb and b[2] >= na) == (c[0] >= nb and c[2] >= na)

    def union(b, c) -> None:
        b[:] = [min(b[0], c[0]), max(b[1], c[1]), min(b[2], c[2]), max(b[3], c[3])]

    grown = True
    while grown:
        grown = False
        for b in blocks:
            for c in all_changes + [tuple(x) for x in blocks if x is not b]:
                if touches(b, c) and not (c[0] >= b[0] and c[1] <= b[1] and c[2] >= b[2] and c[3] <= b[3]):
                    union(b, c)
                    grown = True
            kinds = {u["kind"][0] for u in B[b[0]:b[1]] + t.A[b[2]:b[3]]}
            footer = b[0] >= nb and b[2] >= na
            for kind in ("item", "row"):  # one list, every item of it; one table, every row of it: a neighbour of
                if kind not in kinds:  # that kind on both sides, never across the footer's first unit
                    continue
                if b[0] > 0 and b[2] > 0 and B[b[0] - 1]["kind"][0] == kind == t.A[b[2] - 1]["kind"][0] and \
                        (not footer or (b[0] - 1 >= nb and b[2] - 1 >= na)):
                    b[0], b[2], grown = b[0] - 1, b[2] - 1, True
                if b[1] < len(B) and b[3] < len(t.A) and B[b[1]]["kind"][0] == kind == t.A[b[3]]["kind"][0] and \
                        (footer or (b[1] < nb and b[3] < na)):
                    b[1], b[3], grown = b[1] + 1, b[3] + 1, True
        merged: list[list[int]] = []
        for b in sorted(blocks):
            if merged and touches(merged[-1], b):
                union(merged[-1], b)
                grown = True
            else:
                merged.append(b)
        blocks = merged
    return blocks


def _import_gap(prev: dict, cur: dict) -> bool:
    """Whether Google's import puts an empty paragraph between two units (tests/test_docmodel.py `Doc.parse`, held to
    every recorded import): between any two, but beside a heading, after a code block and between a list's items."""
    if prev["kind"][0] == "item" and cur["kind"][0] == "item":
        return False
    return not (cur["kind"][0] == "heading" or prev["kind"][0] in ("heading", "code"))


# PD-006's rewrite, steps 3 and 4: the paragraph and text fields the writer never sets, each set back to its default by
# a field in a request's mask with no value (the Docs API reference: "To reset a property to its default value,
# include its field name in the field mask but leave the field itself unset"), so a block takes none from the
# paragraph or the words its text went into. Measured by the live run's stage 4 (B1, B2, B4, both runs): RESET_TEXT
# changes no word's style and gives an item's bullet `{"underline": false}`; RESET_PARAGRAPH takes a list's indent off
# an item that keeps its bullet. Sent only where what the text went into holds any of it (`_rewrite_block`). SHAPES
# holds the shapes of theirs the live runs proved (tests/test_docmodel.py `stage_rule`); a block rewrite holding
# another is refused
RESET_PARAGRAPH = ("alignment", "direction", "indentEnd", "indentFirstLine", "indentStart", "lineSpacing", "spaceAbove",
                   "spaceBelow", "spacingMode")
RESET_TEXT = ("backgroundColor", "baselineOffset", "fontSize", "foregroundColor", "smallCaps", "underline")
LIST_PRESETS = {"*": "BULLET_DISC_CIRCLE_SQUARE", "-": DASH_PRESET, ".": "NUMBERED_DECIMAL_ALPHA_ROMAN",
                ")": "NUMBERED_DECIMAL_ALPHA_ROMAN_PARENS", "": "BULLET_CHECKBOX"}


def _block_paras(new: list[dict], hnew: list[tuple], refuse) -> list[dict]:
    """The paragraphs Google's import makes of the file's units `new`, `hnew` what each holds beyond its words: each
    its characters (character, styles, link), its named style, its list (`LIST_PRESETS`'s preset) or none; an empty
    one where the import puts one (`_import_gap`). `refuse(reason)` for what one batch cannot write."""
    def chars(a: dict, heading: bool) -> list[tuple]:
        try:
            words = _chars_of(_with_runs(a, _runs(a)), heading, True)
            # a hard break's U+000B, which Google keeps from an insert (the live run's B1 PA-001 and W8, both runs),
            # only where `proven` holds its place (a line break is a class proven in its place alone)
            if _plain(words).count("\x0b") != sum(1 for tok in a["tokens"] if tok[0] == BREAK):
                refuse("a vertical tab among the words, which Google keeps as a line break")  # (LE-589 raw)
            unwritable(_plain(words).replace("\x0b", ""))
            _white_written(_plain(words).replace("\x0b", ""))
        except Whole as w:
            refuse(w.what or w.key)
        return words

    out: list[dict] = []
    prev = None
    for a, h in zip(new, hnew):
        k = a["kind"]
        if prev is not None and _import_gap(prev, a):
            out.append({"chars": [], "named": "NORMAL_TEXT", "list": None})
        if k[0] in UNIT_NAMES and k[0] not in ("para", "heading", "item", "code"):
            refuse({"row": "it holds a table, which no request is proven to make yet",
                    "rule": "it holds a rule, which no request makes",
                    "html": "it holds an HTML block, which no request makes"}.get(
                k[0], f"it holds {UNIT_NAMES[k[0]]}, which no request makes"))
        if k[3] or (k[0] != "item" and k[4]):
            refuse("it holds a quote or a block inside a list item, whose indent no request is proven to set")
        if h[2]:
            refuse("it holds an image")
        if h[3]:
            refuse("white space at a unit's start or end, which no request is proven to write")
        if k[0] == "code":  # never reached from `_rewrite_block`, which keeps the gdoc's code blocks
            refuse(NEW_CODE_BLOCK)  # (`_rewrite_around_code`): no request makes one
        elif k[0] == "heading":
            out.append({"chars": chars(a, True), "named": f"HEADING_{int(k[1][1:])}", "list": None})
        elif k[0] == "item":
            if k[4] > 1:
                refuse("a nested list, which no request is proven to write yet")
            if k[2] not in ("", "open"):
                refuse("a ticked box, which one batch cannot write again")
            family, start, loose = h[0][1], h[0][2], h[0][3]
            if loose or len(h[0]) > 4:
                refuse("a blank line between two items, which no request is proven to write")
            if family not in LIST_PRESETS:
                refuse(f"a list of `{family}` items, whose bullet no preset is measured to give")
            if start not in (None, 1):
                refuse("a numbered list that does not start at 1, which no request sets")
            key = (LIST_PRESETS[family], family)
            if prev is not None and prev["kind"][0] == "item" and out and out[-1]["list"] not in (None, key):
                refuse("two lists side by side, which Google may join")
            out.append({"chars": chars(a, False), "named": "NORMAL_TEXT", "list": key})
        else:
            out.append({"chars": chars(a, False), "named": "NORMAL_TEXT", "list": None})
        prev = a
    return out


# What Google's import sets on words beyond the style the writer names: a code span's green, the same in every code span
# of every recorded import (a paragraph's, an item's, a heading's, a cell's), and a link's blue with an underline, which
# `updateTextStyle` sets too when it puts a link on (every recorded D27 and live link)
CODE_COLOR = {"color": {"rgbColor": {"red": 0.09411765, "green": 0.5019608, "blue": 0.21960784}}}
LINK_COLOR = {"color": {"rgbColor": {"red": 0.06666667, "green": 0.33333334, "blue": 0.8}}}
KEPT_FIELDS = {"backgroundColor": "a highlight", "baselineOffset": "a raised or lowered word",
               "fontSize": "a font size", "smallCaps": "small capitals", "underline": "an underline",
               "weightedFontFamily": "a font"}


def _set_by_hand(ts: dict) -> dict:
    """The fields of words' text style that neither the file nor Google's import of it gives: a person's, set in the
    gdoc. Not among them: bold, italic, strikethrough, a link and the code font, which the reading holds; a link's own
    blue and underline; a code span's green, which stays on words whose code font a write took off."""
    out = {k: v for k, v in ts.items() if k in KEPT_FIELDS and v not in (None, False, {}, "NONE")}
    if (ts.get("weightedFontFamily") or {}).get("fontFamily") == _MONO["fontFamily"]:
        out.pop("weightedFontFamily", None)
    if ts.get("link"):
        out.pop("underline", None)
    color = ts.get("foregroundColor")
    if color and color not in (CODE_COLOR, LINK_COLOR if ts.get("link") else None):
        out["foregroundColor"] = color
    return out


def _set_in_code(ts: dict) -> dict:
    """`_set_by_hand` in a code block, less what Google itself gives code: its font, size and syntax colours."""
    return {k: v for k, v in _set_by_hand(ts).items() if k not in ("weightedFontFamily", "fontSize", "foregroundColor")}


def _says_something(v) -> bool:
    """Whether a paragraph field's value shows: not a length of 0, a border of no width, no shading, a false."""
    if isinstance(v, dict):
        return any(_says_something(x) for k, x in v.items() if k not in ("unit", "dashStyle"))
    return v not in (None, False, 0, "", "START", "LEFT_TO_RIGHT")


def _own_alignments(paras: list[dict]) -> None:
    """Each cell's paragraph marked `own_alignment` where its column's cells are not aligned alike: Google's import
    aligns a column's cells alike, as the md's column says, so another alignment in it is a person's (which cell's
    is not told, so each cell's is held)."""
    columns = collections.defaultdict(list)
    for q in paras:
        if q["cell"]:
            columns[q["cell"][0], q["cell"][2]].append(q)
    for cells in columns.values():
        mixed = len({json.dumps(q["style"].get("alignment")) for q in cells}) > 1
        for q in cells:
            q["own_alignment"] = mixed


def _cell_aside(p: dict, fields) -> list[str]:
    """Of a paragraph's fields, those `_formatting_lost` holds: in a table's cell all but its alignment, which is the
    md's column's unless its column's cells are not aligned alike (`own_alignment`, a person's: the every-case fuzz
    of a person's formatting, a centred cell's word moved into a paragraph), and what `insertTable` gives every cell
    it makes (MADE_CELL_PARAGRAPH); a cell's shading or indent is a person's (the fuzz of a person's formatting since
    the fourth live run's shapes: a cell's shaded word moved to another cell, the shading not with it)."""
    return [k for k in fields if not (p["cell"] and (k == "alignment" and not p.get("own_alignment") or
                                                     k in MADE_CELL_PARAGRAPH and
                                                     p["style"].get(k) == MADE_CELL_PARAGRAPH[k]))]


def _paragraph_by_hand(p: dict) -> list[str]:
    """The paragraph fields of one of the Doc's paragraphs that Google's import of a file gives none of its kind: a
    person's. An item's own indent by its level and its list's spacing are the import's."""
    out = []
    for k, v in sorted(p["style"].items()):
        if k in ("namedStyleType", "headingId") or not _says_something(v):
            continue
        if p["bullet"] and (k == "spacingMode" or k in ("indentStart", "indentFirstLine") and
                            (v or {}).get("magnitude") == 36 * p["level"] + (36 if k == "indentStart" else 18)):
            continue
        if p["quote"] and k in ("indentStart", "indentFirstLine", "indentEnd"):
            continue
        out.append(k)
    return out


def _words_at(chars: list) -> list[tuple[int, int, str]]:
    """The words of a run of characters, each (its start, its end, its text): letters, digits, marks, joiners and
    surrogates side by side one word, any other character that is no white space a word of its own."""
    out, k = [], 0
    text = [c[0] for c in chars]

    def joined(c: str) -> bool:
        return c.isalnum() or c == "_" or "\ud800" <= c <= "\udfff" or \
            unicodedata.category(c) in ("Mn", "Mc", "Me", "Cf")

    while k < len(text):
        j = k + 1
        if joined(text[k]):
            while j < len(text) and joined(text[j]):
                j += 1
        if not text[k].isspace():
            out.append((k, j, "".join(text[k:j])))
        k = j
    return out


def _put_colors(old: list[dict], paras: list[dict]) -> None:
    """The colour of each character of a rewritten block's paragraphs `paras` (`colors`), from the Doc's paragraphs
    `old` they are written over: a word that stands in both keeps its own, whoever set it; one put in place of one
    other takes that one's, as the same change written in place does, where the new words take the style of those they
    replace (EM-001 raw D01); a code span's is the green Google's import gives it (`CODE_COLOR`), but none where the
    Doc's had none, an earlier write's. A link's is the link's own, which the request that puts the link on sets. It
    decides nothing: whether the batch then loses what a person set is `_formatting_lost`'s to say, over the whole
    of it."""
    words = [(text, [(c, ts) for c, ts in zip(p["chars"][i:j], p["raw"][i:j])]) for p in old
             for i, j, text in _words_at(p["chars"])]
    new = []
    for p in paras:
        p["colors"] = [CODE_COLOR if "code" in c[1] and c[2] is None else None for c in p["chars"]]
        new += [(text, p, i, j) for i, j, text in _words_at(p["chars"])]
    pairs, left, put = [], [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [w[0] for w in words], [w[0] for w in new],
                                                       autojunk=False).get_opcodes():
        if tag == "equal" or i2 - i1 == j2 - j1:
            pairs += zip(words[i1:i2], new[j1:j2])
        else:
            left, put = left + words[i1:i2], put + new[j1:j2]
    gone, come = (collections.Counter(x[0] for x in side) for side in (left, put))
    place = {x[0]: x for x in put}
    pairs += [(w, place[w[0]]) for w in left if gone[w[0]] == 1 == come[w[0]]]  # one moved
    for (was, chars), (now, p, i, j) in pairs:
        own = [_set_by_hand(ts).get("foregroundColor") for _, ts in chars]
        if was != now:
            own = own[:1] * (j - i) if all(c == own[0] for c in own) else [None] * (j - i)
        for n, c in enumerate(own):
            if c and p["chars"][i + n][2] is None:
                p["colors"][i + n] = c
            elif was == now and "code" in chars[n][0][1] and not chars[n][1].get("foregroundColor"):
                p["colors"][i + n] = None
    for p in paras:  # the spaces between two words of one colour
        found = _words_at(p["chars"])
        for (_, j, _), (i, _, _) in zip(found, found[1:]):
            c = p["colors"][j - 1]
            if i > j and c == p["colors"][i] != CODE_COLOR and (
                    c or all("code" in x[1] for x in p["chars"][j - 1:i + 1])):  # or of one span that has none
                p["colors"][j:i] = [c] * (i - j)


def _uncolor_requests(start: int, off: list[bool]) -> list[dict]:
    """`updateTextStyle` of `foregroundColor` with no value over each run of the characters `off` marks: the request
    the fourth live run's G7 sent over a word between plain words (both runs, as the model gives it)."""
    reqs, k = [], 0
    while k < len(off):
        j = k + 1
        while j < len(off) and off[j] == off[k]:
            j += 1
        if off[k]:
            reqs.append({"updateTextStyle": {"range": {"startIndex": start + k, "endIndex": start + j},
                                             "textStyle": {}, "fields": "foregroundColor"}})
        k = j
    return reqs


def _color_requests(start: int, colors: list) -> list[dict]:
    """`updateTextStyle` of each run of one colour. Sent before the code font and the link: the font leaves a colour
    as it is (the record's D28 on a code block's words), and the record's D29 proves a colour put on plain words."""
    reqs, k = [], 0
    while k < len(colors):
        j = k + 1
        while j < len(colors) and colors[j] == colors[k]:
            j += 1
        if colors[k]:
            reqs.append({"updateTextStyle": {"range": {"startIndex": start + k, "endIndex": start + j},
                                             "textStyle": {"foregroundColor": colors[k]}, "fields": "foregroundColor"}})
        k = j
    return reqs


class _Sent:
    """The Doc's paragraphs as a batch leaves them, for `_formatting_lost`: each character with its text style and the
    place it had in the Doc as read, none where the batch put it in, so what stayed is told from what was written
    again. Each request the writer sends as the model of a Doc applies it (tests/test_docmodel.py `Doc`, held to
    Google's answers field by field), and held to that model by tests/test_writer.py `sent_fault`; no list, since a
    paragraph's bullet is not looked at but for its indent, which a bullet made or taken off makes other."""

    def __init__(self, doc: dict):
        paras: list[dict] = []
        _doc_paras(doc.get("body", {}).get("content", []), doc.get("lists", {}), paras)
        self.paras, n = [], itertools.count()
        for p in paras:
            p["all"] = [(c[0], ts, next(n)) for c, ts in zip(p["chars"], p["raw"])] + [("\n", p["newline"], next(n))]
            self.paras.append({"start": p["start"], "all": list(p["all"]), "style": dict(p["style"]),
                               "named": p["named"], "cell": p["cell"] or False,
                               "row": p["cell"][:2] if p["cell"] else None,  # the Doc's row it was read in
                               "item": p["bullet"] and p["bullet"].get("listId")})
        self.was, self.taken = paras, None

    def _hit(self, a: int, b: int) -> list[dict]:
        return [p for p in self.paras if p["start"] < max(b, a + 1) and a < p["start"] + len(p["all"])]

    def _shift(self, after: int, by: int, but: list) -> None:
        for p in self.paras:
            if p["start"] >= after and not any(p is q for q in but):
                p["start"] += by

    def apply(self, requests: list[dict]) -> "_Sent":
        for r in requests:
            (name, body), = r.items()
            rng = body.get("range") or {}
            getattr(self, name)(body, rng.get("startIndex", (body.get("location") or {}).get("index", 0)),
                                rng.get("endIndex", 0))
        return self

    def insertText(self, body: dict, at: int, _: int, cells: int = 0) -> None:
        p, = self._hit(at, at + 1)
        off, units_ = at - p["start"], _units16(body["text"])
        before, here = (p["all"][off - 1] if off else None), p["all"][off]
        heading = p["named"] != "NORMAL_TEXT"
        if self.taken is not None and self.taken[0] == at and not heading:
            style = self.taken[1]
            if style.get("link"):
                style = before[1] if before else {}
        elif before is None:
            style = {} if heading else {k: v for k, v in here[1].items() if k not in (
                "link", "underline", "foregroundColor")} if here[1].get("link") else here[1]
        else:
            style = here[1] if before[0] == CODE_MARK else {} if before[0] == "\ufffc" else before[1]
        if style.get("link") and (here[0] == "\n" or here[1].get("link") != style["link"]):
            style = {k: v for k, v in style.items() if k not in ("link", "underline", "foregroundColor")}
        self.taken = None
        every = p["all"][:off] + [(u, style, None) for u in units_] + p["all"][off:]
        self._shift(at + 1, len(units_), [p])
        made, line, start = [], [], p["start"]
        for c in every:
            line.append(c)
            if c[0] == "\n":
                made.append({**p, "start": start, "all": line, "style": dict(p["style"])})
                start, line = start + len(line), []
        k = next(n for n, q in enumerate(self.paras) if q is p)
        self.paras[k:k + 1] = made

    def deleteContentRange(self, _: dict, a: int, b: int) -> None:
        hit = self._hit(a, b)
        first, last = hit[0], hit[-1]
        off = a - first["start"]
        self.taken = (a, first["all"][off][1]) if off >= 0 else None
        head, tail = first["all"][:max(off, 0)], last["all"][b - last["start"]:]
        k = next(n for n, q in enumerate(self.paras) if q is first)
        n = k + len(hit)
        if tail:
            made = [{**(last if len(hit) > 1 else first), "start": a - len(head), "all": head + tail}]
        elif head:
            made, n = [{**first, "all": head + self.paras[n]["all"]}], n + 1
        else:
            made = []
        self.paras[k:n] = made
        self._shift(b, a - b, made)

    def updateTextStyle(self, body: dict, a: int, b: int) -> None:
        fields, new = body["fields"].split(","), body.get("textStyle") or {}
        for p in self._hit(a, b):
            lo, hi = max(a - p["start"], 0), min(b - p["start"], len(p["all"]))
            hi += hi == len(p["all"]) - 1 and "link" not in fields  # a style to the text's end is its newline's too
            for k in range(lo, hi):
                u, ts, was = p["all"][k]
                ts = dict(ts)
                for f in fields:
                    if f == "link" and (ts.get("link") or new.get("link")):
                        ts.pop("underline", None)
                        ts.pop("foregroundColor", None)
                        if new.get("link"):
                            ts.update(underline=True, foregroundColor=LINK_COLOR)
                    if new.get(f):
                        ts[f] = {"weight": 400, **new[f]} if f == "weightedFontFamily" else new[f]
                    else:
                        ts.pop(f, None)
                p["all"][k] = (u, ts, was)

    def updateParagraphStyle(self, body: dict, a: int, b: int) -> None:
        new = body.get("paragraphStyle") or {}
        for p in self._hit(a, b):
            for f in body["fields"].split(","):
                if f == "namedStyleType":  # a named style takes off what all the words of the paragraph hold
                    styles = [ts for u, ts, _ in p["all"][:-1] if u != "\ufffc"]
                    all_ = {k for k, v in (styles[0] if styles else {}).items() if k != "link" and
                            all(ts.get(k) == v for ts in styles)}
                    p["all"] = [(u, {k: v for k, v in ts.items() if k not in all_}, was) for u, ts, was in p["all"]]
                    p["named"] = p["style"]["namedStyleType"] = new[f]
                elif f in new:
                    p["style"][f] = new[f]
                elif f != "direction":
                    p["style"].pop(f, None)

    def createParagraphBullets(self, _: dict, a: int, b: int) -> None:
        for p in self._hit(a, b):
            p["style"].update(indentStart=None, indentFirstLine=None, spacingMode=None)
            p["item"] = "new"

    def deleteParagraphBullets(self, body: dict, a: int, b: int) -> None:
        self.createParagraphBullets(body, a, b)
        for p in self._hit(a, b):
            p["item"] = None

    def insertTable(self, body: dict, at: int, _: int) -> None:
        self.insertText({"text": "\n"}, at, 0)
        size = 1 + body["columns"] * 2
        self._shift(at + 1, 2 + body["rows"] * size, [])
        k = next(n for n, p in enumerate(self.paras) if p["start"] > at)
        self.paras[k:k] = [{"start": at + 4 + r * size + c * 2, "all": [("\n", {}, None)], "style": {},
                            "cell": (at + 1, r, c), "item": None,
                            "named": "NORMAL_TEXT"} for r in range(body["rows"]) for c in range(body["columns"])]


    def insertTableRow(self, body: dict, _: int, __: int) -> None:
        here, r, move = self._row(body)
        below = bool(body.get("insertBelow"))
        last = {p["cell"][2]: p for p in here}  # each cell's last paragraph
        first = {p["cell"][2]: p for p in reversed(here)}  # and its first
        x = here[-1]["start"] + len(here[-1]["all"]) if below else here[0]["start"] - 2
        k = next(n for n, p in enumerate(self.paras) if p is here[-1 if below else 0]) + below
        self._shift(x, 1 + 2 * len(last), [])
        move(r + below, 1)

        def takes(c: int) -> dict:  # the cell's first character's style, but a link and its look (`_row_takes`)
            ts = first[c]["all"][0][1] if len(first[c]["all"]) > 1 else last[c]["all"][-1][1]
            return {f: v for f, v in ts.items() if not ts.get("link") or f not in ("link", "underline",
                                                                                     "foregroundColor")}
        self.paras[k:k] = [{**p, "start": x + 2 + 2 * c, "all": [("\n", takes(c), None)], "item": None,
                            "style": dict(p["style"]), "cell": (p["cell"][0], r + below, c), "row": None}
                           for c, p in sorted(last.items())]

    def deleteTableRow(self, body: dict, _: int, __: int) -> None:
        here, r, move = self._row(body)
        a, b = here[0]["start"] - 2, here[-1]["start"] + len(here[-1]["all"])
        self.paras = [p for p in self.paras if not any(p is q for q in here)]
        self._shift(b, a - b, [])
        move(r + 1, -1)

    def _row(self, body: dict) -> tuple:
        """The paragraphs of the row a request names, its index, and how the rows from one on are numbered again."""
        loc = body["tableCellLocation"]
        s, r = loc["tableStartLocation"]["index"], loc.get("rowIndex", 0)

        def move(first: int, by: int) -> None:
            for p in self.paras:
                if p["cell"] and p["cell"][0] == s and p["cell"][1] >= first:
                    p["cell"] = (s, p["cell"][1] + by, p["cell"][2])
        return [p for p in self.paras if p["cell"] and p["cell"][:2] == (s, r)], r, move


def _rows_lost(doc: dict, requests: list[dict], sent: "_Sent") -> str | None:
    """What the rows a batch deletes would lose of what a person set: on the row or its cells alone (a colour, a
    height, an alignment; `_row_own`), where a word of it is put in somewhere, so that it may have moved; and on
    anything in it, where a row of the same words stays that does not have the same, since two texts cannot say which
    of the two the md deleted. Any other row deleted is deleted."""
    gone = [(x["tableStartLocation"]["index"], x["rowIndex"]) for x in (  # the later rows first, so each index is
        r["deleteTableRow"]["tableCellLocation"] for r in requests if "deleteTableRow" in r)]  # still the Doc's
    looks, rows = _row_looks(doc), collections.defaultdict(list)
    put = {x for p in sent.paras for _, _, x in _words_at([c if c[2] is None else (" ",) for c in p["all"]])}
    for p in sent.was:
        if p["cell"]:
            rows[p["cell"][:2]].append(p)
    texts, hands = ({k: f(k, ps) for k, ps in rows.items()} for f in (
        lambda k, ps: [_plain(p["chars"]) for p in ps],
        lambda k, ps: (looks[k][0], [_set_by_hand(ts) for p in ps for ts in p["raw"]])))  # by value
    for k in gone:
        own, words = _row_own(looks, *k), hands[k][1]
        word = next((x for p in rows[k] for _, _, x in _words_at(p["chars"]) if x in put and WORDLIKE.fullmatch(x)), "")
        if own and word:
            return f"{word[:30]!r}: {', '.join(sorted(own))} set on its table row"
        twins = [hands[x] for x in rows if x not in gone and x[0] == k[0] and texts[x] == texts[k]]
        if (own or any(words)) and twins and hands[k] not in twins:
            return f"{' '.join(texts[k])[:30]!r}: formatting set on one of two rows that read the same"
    return None


def _rows_moved(looks: dict, owned: set, sent: "_Sent") -> str | None:
    """A table row with a look of its own (`_row_own`, by value: a colour, an alignment, set on it, its cells or their
    paragraphs) that the batch keeps, at whatever place, but gives words nearer to another old row of its table than to
    its own: its look would then stand on that row's words. How near an old row is: the share of its words, cell by
    cell, that the new words hold, each word counting the less the more of the table's old rows hold it in that column,
    so that `the` or `yes` in many rows says little; a row is refused only where another old row is strictly nearer,
    and more than half of that row's words are in it.
    So words added to a row, or a cell edited, even wholly to words no other row holds, are written while the row keeps
    more of its own words than of another's. It cannot tell a person who typed into a row most of another row's words,
    or into an empty row, from a row moved, nor two rows of the same words apart: the first is refused, the second
    passes. A row grown into a copy of another, its own words all kept, is as near to both and passes here too; where it
    is written by a rewrite, `_rewrite_rows` refuses it."""
    def cells(paras) -> dict:
        out: dict = collections.defaultdict(lambda: collections.defaultdict(list))
        for key, c, text in paras:
            out[key][c] += re.findall(r"\w+", text)
        return out
    old = cells((p["cell"][:2], p["cell"][2], _plain(p["chars"])) for p in sent.was if p["cell"] and p["cell"][1])
    new = cells((p["row"], p["cell"][2], "".join(u for u, _, _ in p["all"])) for p in sent.paras if p.get("row"))
    held = collections.Counter((k[0], c, w) for k, row in old.items() for c, ws in row.items() for w in set(ws))

    def near(a: dict, b: dict, table: int) -> float:  # the share of row `b`'s words that `a` holds
        whole = sum(1 / held[table, c, w] for c in b for w in b[c])
        return sum(n / held[table, c, w] for c in a for w, n in (collections.Counter(a[c]) & collections.Counter(
            b.get(c, []))).items()) / whole if whole else 0
    for k in sorted(owned & set(new)):
        mine = {c: ws for c, ws in new[k].items()}
        if mine == dict(old[k]):
            continue
        own = max(near(mine, old[k], k[0]), 0.5)
        other = next((j for j in old if j[0] == k[0] and j != k and near(mine, old[j], k[0]) > own), None)
        if other is not None:
            return (f"{' '.join(w for ws in mine.values() for w in ws)[:30]!r}: "
                    f"{', '.join(sorted(_row_own(looks, *k)))} set on its table row, which would hold another "
                    "row's words")
    return None


def _row_own(looks: dict, s: int, r: int) -> set:
    """What a person set on one row of the table at `s`, or its cells, that not every row under the header has with
    the same value, by name."""
    under = [own for (t, n), (own, _) in looks.items() if t == s and n]
    return _names(looks[s, r][0] - (set.intersection(*under) if under else set()))


def _span_colors(doc: dict, plan: "_Plan") -> None:
    """The green of the code spans a plan writes in place, as a block's rewrite gives it: each code font put on words
    that have no colour has before it the green `_put_colors` gives them, read against the Doc's paragraphs the batch
    changes, so a span the Doc held without its green stays without. One whose shape is not proven there is left out:
    the span is written without it, never refused for it. And each code font taken off takes its green with it, by the
    reset of the paragraph's whole text a rewrite sends (stage 4's B2), where that takes nothing else off and its shape
    is proven and no word of it is still code, whose green it would take; else `_greens_mended` takes the green off
    the words alone. A block's own requests have theirs (`_rewrite_block`)."""
    ours = {id(r) for b in plan.blocks for r in b["requests"]}
    if not any(id(r) not in ours and (_puts_code(r) or _takes_code(r)) for _, _, reqs in plan.parts for r in reqs):
        return
    every = plan.requests()
    stay = {was for p in _Sent(doc).apply(every).paras for _, _, was in p["all"]}
    sent, greens, resets = _Sent(doc), {}, {}  # by the font's request, its colours
    for r in every:
        if id(r) not in ours and _puts_code(r):
            rng = r["updateTextStyle"]["range"]
            for p in sent._hit(rng["startIndex"], rng["endIndex"]):
                if _in_code_block(sent.paras, p):
                    continue
                here = [rng["startIndex"] <= p["start"] + n < rng["endIndex"] for n in range(len(p["all"]) - 1)]
                ids = {was for _, _, was in p["all"]}
                para = {"chars": [(u, {"code"} if in_ or _is_code(ts) else set(), (ts.get("link") or {}).get("url"))
                                  for (u, ts, _), in_ in zip(p["all"], here)]}
                _put_colors([q for q in sent.was if any(was not in stay or was in ids for _, _, was in q["all"])],
                            [para])
                greens.setdefault(id(r), []).extend(_color_requests(p["start"], [
                    c if in_ and c == CODE_COLOR and not ts.get("foregroundColor") else None
                    for c, in_, (_, ts, _) in zip(para["colors"], here, p["all"])]))
        sent.apply([r])
        if id(r) not in ours and _takes_code(r):
            rng = r["updateTextStyle"]["range"]
            for p in sent._hit(rng["startIndex"], rng["endIndex"]):
                styles = [ts for _, ts, _ in p["all"][:-1]]
                if any(ts.get("foregroundColor") for ts in styles) and not any(map(_is_code, styles)) and all(
                        ts.get(f) in (None, False, "NONE", {}) or f == "foregroundColor" and ts[f] == CODE_COLOR
                        for ts in styles for f in RESET_TEXT):
                    resets.setdefault(id(r), []).append({"updateTextStyle": {
                        "range": {"startIndex": p["start"], "endIndex": p["start"] + len(styles)}, "textStyle": {},
                        "fields": ",".join(RESET_TEXT)}})
    for _, _, reqs in plan.parts:
        reqs[:] = [x for r in reqs for x in (*greens.get(id(r), ()), r, *resets.get(id(r), ()))]
    put = {id(x) for xs in (*greens.values(), *resets.values()) for x in xs}
    every = plan.requests()
    bad = {id(r) for r, shape in zip(every, request_shapes(doc, every)) if id(r) in put and not proven(shape)}
    for _, _, reqs in plan.parts if bad else ():
        reqs[:] = [r for r in reqs if id(r) not in bad]


def _greens_wrong(doc: dict, requests: list[dict]) -> tuple[list, list]:
    """Where a batch leaves a code span's green otherwise than the code font, outside a code block (PD-006, "The
    code-span green"): the characters, by paragraph of the Doc it leaves, as (the paragraph, the indexes to make green,
    the indexes to take the green off). Green wanted, on a character in the code font with no colour, of a code span
    that stays: one that was code and green before; or one put in, in a span whose nearest kept character is code and
    green, or in a span of new characters alone whose words a green span of the Doc held, a span written again. A new
    span the Doc never held, or kept words made one, is left as written: `_span_colors` gives it the green where a
    request is proven to. Green unwanted: on a character not in the code font, which the batch put in or took the code
    font off, or which had no green before."""
    every = _Sent(doc)
    was = {i: ts for q in every.paras for _, ts, i in q["all"]}
    held = {w for q in every.paras if not _in_code_block(every.paras, q) for w in _code_runs(q["all"], CODE_COLOR)}
    sent = every.apply(requests)
    out_on, out_off = [], []
    for p in sent.paras:
        if _in_code_block(sent.paras, p):
            continue
        chars = p["all"][:-1]
        on, off = [], []
        for n, (u, ts, i) in enumerate(chars):
            code, color = _is_code(ts), ts.get("foregroundColor")
            old = was.get(i) if i is not None else None
            if code and not color and not u.isspace():
                if old is None:
                    kept = next((c for side in (range(n - 1, -1, -1), range(n + 1, len(chars)))
                                 for k in side for c in [chars[k]] if c[2] is not None and _is_code(c[1])
                                 and all(_is_code(x[1]) for x in chars[min(k, n):max(k, n) + 1])), None)
                    if kept is not None and kept[1].get("foregroundColor") == CODE_COLOR or \
                            kept is None and _code_run_at(chars, n) in held:
                        on.append(n)
                elif _is_code(old) and old.get("foregroundColor") == CODE_COLOR:
                    on.append(n)
            elif not code and color == CODE_COLOR and (old is None or _is_code(old) or
                                                       old.get("foregroundColor") != CODE_COLOR):
                off.append(n)
        if on:
            out_on.append((p, on))
        if off:
            out_off.append((p, off))
    return out_on, out_off


def _code_runs(chars: list, color) -> list[str]:
    """The words of each run of characters in the code font whose first has `color`, spaces at its edges taken off."""
    out, k = [], 0
    while k < len(chars):
        if not _is_code(chars[k][1]):
            k += 1
            continue
        j = k
        while j < len(chars) and _is_code(chars[j][1]):
            j += 1
        if chars[k][1].get("foregroundColor") == color:
            out.append("".join(c[0] for c in chars[k:j]).strip())
        k = j
    return out


def _code_run_at(chars: list, n: int) -> str:
    """The words of the run of characters in the code font that holds character `n`, spaces at its edges taken off."""
    i = j = n
    while i and _is_code(chars[i - 1][1]):
        i -= 1
    while j < len(chars) and _is_code(chars[j][1]):
        j += 1
    return "".join(c[0] for c in chars[i:j]).strip()


def _greens_mended(doc: dict, plan: "_Plan") -> None:
    """Requests that leave each code span's green with its code font (`_greens_wrong`), after the plan's own, in the
    Doc it leaves: the green put on as Google's import gives it, `CODE_COLOR` (`_color_requests`), and taken off by
    `foregroundColor` with no value (`_uncolor_requests`, as the fourth live run's G7 and H2 sent it). One whose shape
    is not proven there is left out, and the write is then refused by `_formatting_lost`'s check of the green."""
    every = plan.requests()
    if not every:
        return
    try:
        on, off = _greens_wrong(doc, every)
    except (ValueError, IndexError, KeyError, StopIteration):  # a batch `_Sent` cannot apply: the check says so
        return
    fix = []
    for p, ns in on:
        fix += _color_requests(p["start"], [CODE_COLOR if n in ns else None for n in range(len(p["all"]) - 1)])
    for p, ns in off:
        fix += _uncolor_requests(p["start"], [n in ns for n in range(len(p["all"]) - 1)])
    if not fix:
        return
    shapes = request_shapes(doc, every + fix)[len(every):]
    fix = [r for r, shape in zip(fix, shapes) if proven(shape)]
    plan.add(-1, fix)


def _inner_link_lost(doc: dict, requests: list[dict]) -> str | None:
    """A link of the gdoc's to its own heading or bookmark (`headingId`, `bookmarkId`: no address, which the md
    cannot hold; Google's export writes it `#slug`, the fourth live run's G5) that a batch would delete, or put
    another link over: the md's `#slug` written again is an address, not that link (not measured to lead anywhere)."""
    every = _Sent(doc)
    inner = {i: ts["link"] for q in every.paras for _, ts, i in q["all"]
             if ts.get("link") and not ts["link"].get("url")}
    if not inner:
        return None
    kept = {i: ts.get("link") for q in every.apply(requests).paras for _, ts, i in q["all"] if i in inner}
    for q in _Sent(doc).paras:
        for u, ts, i in q["all"]:
            if i in inner and kept.get(i) != inner[i]:
                words = "".join(c[0] for c in q["all"] if c[2] in inner)[:30]
                return f"{words!r}: a link to a heading or a bookmark of the gdoc, which the md writes as an address"
    return None


def _green_lost(doc: dict, requests: list[dict]) -> str | None:
    """The code span's green a batch would take off a code span or put on words that are not code, in words, or
    None (`_greens_wrong`): the check `_formatting_lost` leaves to this, since that green is never a colour a person
    set to it."""
    try:
        on, off = _greens_wrong(doc, requests)
    except (ValueError, IndexError, KeyError, StopIteration):
        return "a batch md2gdoc cannot read the code spans' green after"
    for side, said in ((off, "the code span's green put on words that are not code"),
                       (on, "the code span's green taken off a code span")):
        for p, ns in side:
            words = "".join(p["all"][n][0] for n in ns)[:30]
            return f"{words!r}: {said}"
    return None


def _is_code(ts: dict) -> bool:
    return (ts.get("weightedFontFamily") or {}).get("fontFamily") == _MONO["fontFamily"]


def _takes_code(r: dict) -> bool:
    """Whether a request takes the code font, or any, off words."""
    body = r.get("updateTextStyle") or {}
    return body.get("fields") == "weightedFontFamily" and not body.get("textStyle")


def _puts_code(r: dict) -> bool:
    """Whether a request puts the code font on words."""
    return _is_code((r.get("updateTextStyle") or {}).get("textStyle") or {})


def _in_code_block(paras: list[dict], p: dict) -> bool:
    """Whether a paragraph is a line of a code block: one opens at a code mark, to the paragraph of the next."""
    code = False
    for q in paras:
        opens = q["all"][0][0] == CODE_MARK
        if q is p:
            return code or opens
        code = code != opens
    return False


def _between_spaces(chars: list) -> list[tuple[int, int, str]]:
    """The runs between white space, each (its start, its end, its text): words with the punctuation they carry, so a
    full stop alone is no sign that two texts are at the same place."""
    out: list[list[int]] = []
    for k, c in enumerate(chars):
        if not c[0].isspace():
            if out and out[-1][1] == k:
                out[-1][1] = k + 1
            else:
                out.append([k, k + 1])
    return [(i, j, "".join(c[0] for c in chars[i:j])) for i, j in out]


def _core(chars: list) -> tuple[int, int]:
    """Where a word stands without the punctuation at its ends; all of it where it is nothing else."""
    letters = [k for k, c in enumerate(chars) if c[0].isalnum() or "\ud800" <= c[0] <= "\udfff"]
    return (letters[0], letters[-1] + 1) if letters else (0, len(chars))


def _stands(old: list[str], new: list[str]) -> tuple[list[set], list[bool]]:
    """Where each word of `old` may stand in `new`: over every longest way to line the two up in order, the places it
    is the same word at, and those of a word put in where it stood; none where it is gone and nothing stands there,
    whichever way is taken. And for each word of `new` whether every way leaves it one of `old`'s. A word said more
    than once in either is the same only beside a word that is the same, or at the same end: alone it shows no place."""
    n, m = len(old), len(new)
    often = {x for seq in (old, new) for x, c in collections.Counter(seq).items() if c > 1}
    a, b = ["", *old, ""], ["", *new, ""]

    def same(i: int, j: int) -> bool:
        return old[i] == new[j] and (old[i] not in often or a[i] == b[j] or a[i + 2] == b[j + 2])

    head, tail = ([[0] * (m + 1) for _ in range(n + 1)] for _ in range(2))
    for i in range(n):
        for j in range(m):
            head[i + 1][j + 1] = head[i][j] + 1 if same(i, j) else max(head[i][j + 1], head[i + 1][j])
    for i in reversed(range(n)):
        for j in reversed(range(m)):
            tail[i][j] = tail[i + 1][j + 1] + 1 if same(i, j) else max(tail[i + 1][j], tail[i][j + 1])
    best = head[n][m]
    at = [{j for j in range(m) if head[i][j] + tail[i + 1][j + 1] + same(i, j) == best} for i in range(n)]
    return at, [all(head[i][j] + tail[i][j + 1] < best for i in range(n + 1)) for j in range(m)]


INDENTS = {"indentStart", "indentFirstLine", "spacingMode"}  # which every item has, and an empty line of a loose list
MOST_WORDS = 4_000_000  # the most pairs of words `_stands` lines up: about two seconds; more is refused, not guessed


def _moved_paragraph(old: list[dict], paras: list[dict], n: dict) -> bool:
    """Whether the word `n` put in is the whole text of a paragraph of the gdoc that held it once, and no paragraph
    after the batch but its own holds that text: the paragraph moved to where `n` stands."""
    def text(p: dict) -> str:
        return "".join(c[0] for c in p["all"][:-1]).strip()
    src = [w for w in old if w["text"] == n["text"]]
    return len(src) == 1 and text(src[0]["of"]) == n["text"] and \
        not any(text(p) == n["text"] for p in paras if p is not n["of"])


def _formatting_lost(doc: dict, requests: list[dict]) -> str | None:
    """What a batch would lose of the formatting a person set in the gdoc, in words, or None: the one check every
    planned write passes, in place or by a block's rewrite, over the batch as a whole and the Doc it leaves (`_Sent`),
    never in one path of the writer (PT-066 plan step 6's remainder, the gate's second round). The burden is on the
    batch. A word with hand-set fields (`_set_by_hand`):
    - whose characters stayed, all or some, has them still;
    - written again, the words of the old text and the new lined up between what stayed (`_stands`), has them at every
      place it may stand now, as the same word or one put in where it stood: a typo corrected, a word split, joined or
      replaced keeps them, as in the editor, or is a loss;
    - is deleted only where that is sure: no such place, and its text in nothing the batch puts in; else a word with
      its text that the batch puts in has its fields.
    A paragraph with hand-set fields (`_paragraph_by_hand`, a table's cells aside, whose alignment is the file's) has
    them where most of its words went (`homes`), and the words put in where one wholly gone stood have them. In a code
    block its font, size, colours and paragraph fields are Google's, the rest a person's (`_set_in_code`).
    And nothing a person set spreads: a word that stood in the Doc plain, once, is plain still; a paragraph has no
    field that none of those its words came from had; a paragraph of new words alone has only what a formatted one it
    stands for had, or most of the characters of the body text beside it have, headings skipped (`shared`), as a person
    expects in a gdoc of one font or spacing.
    Not a loss: words put in beside formatted ones of one paragraph, or a paragraph joined to a formatted one, taking
    the formatting, as in the editor; a code span's green; white space's own formatting. Not seen: a formatted word
    both moved and corrected, read as deleted, but where the gdoc held it once, its paragraph is gone and a new word
    much like it is put in; which of several words alike is which, where their places do not say."""
    sent = _Sent(doc)
    _own_alignments(sent.was)
    rows = any("deleteTableRow" in r for r in requests)
    by_hand = any(_cell_aside(p, _paragraph_by_hand(p)) or any(map(_set_by_hand, p["raw"])) for p in sent.was)
    looks = _row_looks(doc) if any(p["cell"] for p in sent.was) else {}
    owned = {k for k in looks if k[1] and _row_own(looks, *k)}  # body rows with a look the others do not all have
    if not rows and not by_hand and not owned:
        return None
    sent.apply(requests)
    _own_alignments(sent.paras)
    if rows and (lost := _rows_lost(doc, requests, sent)):
        return lost
    if owned and (lost := _rows_moved(looks, owned, sent)):
        return lost
    if not by_hand:
        return None

    def words(paras: list, own) -> list[dict]:
        out = []
        for p in paras:
            code = p["code"]
            found = [{"raw": x, "at": p["all"][i:j], "para": own(p), "of": p}
                     for i, j, x in _between_spaces(p["all"][:-1])]
            for w in found:
                i, j = _core(w["at"])  # the word a place is told by, `beta` in `beta,`
                w["text"] = w["raw"][i:j]
                w["hand"] = [(_set_in_code if code else _set_by_hand)(ts) for _, ts, _ in w["at"]]
                w["ids"] = {was for _, _, was in w["at"] if was is not None}
            out += found
        return out

    for paras in (sent.was, sent.paras):  # the lines of a code block have the fields Google gives code
        code = False
        for p in paras:
            opens = p["all"][0][0] == CODE_MARK
            p["code"] = code or opens
            code = code != opens
    by_hand = {id(p): {k: p["style"][k] for k in _cell_aside(p, _paragraph_by_hand(p))} for p in sent.was
               if not p["code"]}
    old = words(sent.was, lambda p: by_hand.get(id(p), {}))
    fields = {k for f in by_hand.values() for k in f}
    new = words(sent.paras, lambda p: {k: p["style"][k] for k in _cell_aside(p, fields)
                                       if _says_something(p["style"].get(k))})

    def said(w: dict, what: str = "") -> str:
        hand = next((h for h in w["hand"] if h), {})
        name = KEPT_FIELDS.get(min(hand), "a colour") if hand else ", ".join(w["para"]) + " set on its paragraph"
        return f"{w['text'][:30]!r}: {name}{what}"

    def alike(w: dict, n: dict) -> bool:
        """Whether the new word `n` has what `w` had: character for character where they are one word, else all of it
        alike; and the punctuation at each end, counted from the word, has it where `w`'s stood."""
        (i, j), (k, m) = (_core(x["at"]) for x in (w, n))
        same = w["hand"][i:j] == n["hand"][k:m] if [c[0] for c in w["at"][i:j]] == [c[0] for c in n["at"][k:m]] else \
            all(h == w["hand"][i] for h in [*w["hand"][i:j], *n["hand"][k:m]])
        x, y = ([(c[0], h) for c, h in zip(v["at"], v["hand"])] for v in (w, n))
        return same and all(g == h for side in (zip(x[:i][::-1], y[:k][::-1]), zip(x[j:], y[m:]))
                            for (c, g), (d, h) in side if c == d or g) and \
            all(n["para"].get(q) == v for q, v in w["para"].items())

    where = {x: n for n, w in enumerate(new) for x in w["ids"]}
    count = [collections.Counter(w["text"] for w in side) for side in (old, new)]
    ends, owed = [(-1, -1)], set()  # `owed`: the new words that stand for a word with formatting
    partly: dict = {}  # a word of which some characters stayed, others written again: where it stands, what it kept
    for k, w in enumerate(old):
        here = sorted({where[x] for x in w["ids"] if x in where})
        now = {was: h for n in here for (_, _, was), h in zip(new[n]["at"], new[n]["hand"]) if was is not None}
        kept = [now[was] == h for (_, _, was), h in zip(w["at"], w["hand"]) if h and was in now]
        if not all(kept):
            return said(w)
        if len(here) == 1 and w["raw"] == new[here[0]]["raw"] and len(w["ids"] & new[here[0]]["ids"]) == len(w["at"]):
            ends.append((k, here[0]))  # it stayed whole
            if any(new[here[0]]["para"].get(x) != v for x, v in w["para"].items()):
                return said({**w, "hand": []})
            owed.add(here[0])
        elif kept and not any(w["text"] == new[n]["text"] for n in here) and \
                sum(was in now for _, _, was in w["at"][slice(*_core(w["at"]))]) * 2 >= len(w["text"]):
            if all(was in now for (_, _, was), h in zip(w["at"], w["hand"]) if h):
                partly[id(w)] = set(here)
            elif not any(alike({**w, "para": {}}, new[n]) for n in here):
                return said(w)  # a formatted character of it was written again without its formatting
            if len(here) == 1 and here[0] > ends[-1][1] and new[here[0]]["para"] == w["para"] and \
                    not count[1][w["text"]] and not count[0][new[here[0]]["text"]] and \
                    len(w["ids"] & new[here[0]]["ids"]) >= (min(3, len(w["at"])) if new[here[0]]["text"].startswith(
                        w["text"]) or new[here[0]]["text"].endswith(w["text"]) else max(3, len(w["at"]) * 2 / 3)):
                ends.append((k, here[0]))  # most of its characters stayed: its place is known, whatever is beside it
                owed.add(here[0])
    stays = dict(ends[1:])
    ends.append((len(old), len(new)))
    left, put = [], []
    for (k1, n1), (k2, n2) in zip(ends, ends[1:]):  # what is written again between two words that stayed
        if (k2 - k1) * (n2 - n1) > MOST_WORDS:
            return "more words than md2gdoc can line up with the md's"
        was = old[k1 + 1:k2]
        at, same = _stands([w["text"] for w in was], [w["text"] for w in new[n1 + 1:n2]])
        put += [n1 + 1 + j for j, one in enumerate(same) if not one]
        left += [(w, [n1 + 1 + j for j in places]) for w, places in zip(was, at)]
    written = {n: new[n]["text"] for n in put}
    # where each paragraph went: the new one that holds most of its words, stayed or put in, at least half of them
    words_of: dict = {}  # by paragraph, in both
    for side in (old, new):
        for n, w in enumerate(side):
            words_of.setdefault(id(w["of"]), []).append(n)
    texts = collections.defaultdict(list)
    again = sorted(set(range(len(new))) - set(stays.values()))
    for n in again:
        texts[new[n]["text"]].append(n)
    came: dict = {}  # a new paragraph, the first word of each old one a word of which is in it, and how many are
    homes, settled = {}, {}
    for p, ks in words_of.items():
        if ks and (ks[-1] >= len(old) or id(old[ks[0]]["of"]) != p):
            continue
        votes: dict = collections.Counter()
        free = collections.Counter((id(new[n]["of"]), t) for t in {old[k]["text"] for k in ks}
                                   for n in texts.get(t, ()))
        for k in ks:
            at = {id(new[where[x]]["of"]) for x in old[k]["ids"] if x in where} if k in stays or all(
                x in where for x in old[k]["ids"]) else set()
            for q in at:
                votes[q] += 1
            for q in {id(new[n]["of"]) for n in texts.get(old[k]["text"], ())} if not at else ():
                if free[q, old[k]["text"]]:
                    free[q, old[k]["text"]] -= 1
                    votes[q] += 1
        best = max(votes.values(), default=0)
        homes[p] = [q for q, c in votes.items() if c == best] if best * 2 >= len(ks) else []
        for q, c in votes.items():
            came.setdefault(q, []).append((old[ks[0]], c))
        for q in homes[p]:
            if [old[k]["text"] for k in ks] == [new[n]["text"] for n in words_of[q]]:
                settled.update({n: p for n in words_of[q]})  # it moved whole: its words stand for themselves
    for p, qs in homes.items():
        w = old[words_of[p][0]]
        if not qs or w["of"]["code"]:
            continue
        there = [new[words_of[q][0]]["para"] for q in qs]
        if w["para"] and not any(all(x.get(f) == v for f, v in w["para"].items()) for x in there):
            return said({**w, "hand": []})
    for q, froms in came.items():  # and a paragraph has no field that none of those its words came from had, where most
        n = new[words_of[q][0]]  # of its words came from them, or most of theirs to it
        more = [f for f, v in n["para"].items() if f not in INDENTS and
                not any(w["para"].get(f) == v for w, _ in froms)]
        if more and not n["of"]["code"] and not all(w["of"]["code"] for w, _ in froms) and (
                sum(c for _, c in froms) * 2 >= len(words_of[q]) or any(q in homes[id(w["of"])] for w, _ in froms)):
            return said({**n, "hand": [], "para": {f: 1 for f in more}}, ", which its paragraph would take")
    alone = {w["text"]: w for w in old if count[0][w["text"]] == count[1][w["text"]] == 1}
    for n in again:  # a word that stood in the Doc, once in both, has nothing it did not have there
        w = alone.get(new[n]["text"])
        if w and any(all(g.get(f) != v for g in w["hand"]) for h in new[n]["hand"] for f, v in h.items()):
            return said(new[n], ", which a word moved beside it would take")
    kept_there = {id(w["of"]) for froms in came.values() for w, _ in froms if w["para"]} - {
        id(w["of"]) for q, froms in came.items() for w, _ in froms if not all(
            new[words_of[q][0]]["para"].get(f) == v for f, v in w["para"].items())}
    stand = {id(w["of"]) for w, places in left if places} | {id(old[k]["of"]) for k, _ in ends[1:-1]}
    for k, (w, places) in enumerate(left):
        if not any(w["hand"]) and not w["para"]:
            continue
        places = [n for n in places if settled.get(n, id(w["of"])) == id(w["of"])]
        stands = id(w["of"]) in kept_there
        if any(w["hand"]) or not stands:
            owed.update(places)
        moved = [n for n in put if written[n] == w["text"] and n not in places]
        unique = count[0][w["text"]] == 1 == count[1][w["text"]]
        if moved and (any(w["hand"]) or not places and id(w["of"]) not in stand or w["para"] and unique):
            # its text is put in elsewhere: the word moved, its formatting with it (its paragraph's where all of that
            # went)
            part = w if id(w["of"]) not in stand or unique else \
                {**w, "para": {}}  # a word the gdoc held once, moved alone out of a paragraph a person formatted,
            # takes that formatting with it, though its paragraph stands (the every-case fuzz of a person's formatting,
            # seed 7, trial 29909: `w2q` moved from an item with a border into a cell)
            if not any(alike(part, new[n]) for n in moved):
                return said(w)
            owed.update(moved)
        if any(w["hand"]) and not places and not moved and count[0][w["text"]] == 1 and not count[1][w["text"]] and \
                id(w["of"]) not in stand and not any(
                alike(w, new[n]) for n in put if not count[0][written[n]] and
                difflib.SequenceMatcher(None, written[n], w["text"]).ratio() >= .75) and any(
                not count[0][written[n]] and difflib.SequenceMatcher(None, written[n], w["text"]).ratio() >= .75
                for n in put):  # a formatted word the gdoc held once, its paragraph gone, and a new word much like
            # it put in elsewhere: moved and corrected, which two texts cannot tell from a delete, so its formatting
            # goes with it (the every-case fuzz of a person's formatting, seed 2027, trial 33514: `w1q` underlined,
            # its paragraph deleted, `w1x6q` put in a new item)
            return said(w)
        # or a word it stood beside moved, another in its place
        for step in (-1, 1) if not places and not moved else ():
            beside = left[k + step][0]["text"] if 0 <= k + step < len(left) else None
            places = places + [n - step for n in put if written[n] == beside != w["text"] and n - step in written and
                               written[n - step] != (left[k - step][0]["text"] if 0 <= k - step < len(left) else None)]
        for n in places:  # (its paragraph stands, its formatting on it: another word put in elsewhere needs none of it)
            if w["para"] and not stands and new[n]["text"] != w["text"] and count[0][new[n]["text"]] == 1 and \
                    new[n]["para"] and _moved_paragraph(old, sent.paras, new[n]):  # a paragraph a person formatted,
                # none of its words left, given the one word of another paragraph that now stands nowhere else: that
                # paragraph moved there, not a person's words typed over its own (the every-case fuzz of a person's
                # formatting, trial 21631: a cell kept with the next given the header cell `w1q`, which became
                # `w1q w9q`)
                return said(w, ", which another paragraph's words put in its place would take")
            v = {**w, "para": {}} if stands and new[n]["text"] != w["text"] else w
            if not (alike(v, new[n]) or n in partly.get(id(w), ()) and all(
                    new[n]["para"].get(x) == y for x, y in v["para"].items())):
                return said(w)
    for w, places in left:  # a plain word that stands in one place alone, with the formatting of one deleted beside it
        if not any(w["hand"]) and len(places) == 1 and w["text"] == new[places[0]]["text"] and \
                places[0] not in owed and any(new[places[0]]["hand"]):
            return said(new[places[0]], ", which a word beside it would take")
    # a paragraph none of whose words stayed: it may have what the text around it shares, as a person expects of a new
    # one: the body paragraphs before and after it both, the one there is at the gdoc's end, or an item's whole list.
    # A heading has a look of its own, and one md2gdoc put in has none of the gdoc's font: it says nothing of body text
    paras = [p for p in sent.paras if id(p) in words_of]
    fresh = {id(p) for p in paras if not any(was is not None for _, _, was in p["all"][:-1])}
    known = {id(p) for p in paras if not p["code"]} - fresh  # a code block's own font and size say nothing

    def shared(p: dict) -> tuple[dict, dict]:
        n = next(n for n, x in enumerate(paras) if x is p)
        sides, items = [], []
        for side in (paras[:n][::-1], paras[n + 1:]):
            side = [x for x in side if id(x) in known]
            sides.append(([x for x in side if x["named"] == "NORMAL_TEXT" or p["named"] != "NORMAL_TEXT"], side))
            items += [x for x in itertools.takewhile(lambda x: x["item"] and x["item"] == p["item"], side)
                      if id(x) in known]
        # where headings alone stand on one side, the other side's next paragraph speaks for it
        near = items or [x for (body, _), (other, all_) in zip(sides, sides[::-1])
                         for x in body[:1 + (bool(all_) and not other)]]
        hands = []  # each with what most of its characters have, a code span's and a footnote's number aside: words
        for x in near:  # a rewrite put in it have none
            own = [h for k in words_of[id(x)] for c, h in zip(new[k]["at"], new[k]["hand"])
                   if c[0] != "\ufffc" and not _is_code(c[1])]
            runs = [[h, len(list(g))] for h, g in itertools.groupby(own)]
            hands += [{f: v for h, _ in runs for f, v in h.items()
                       if sum(n for y, n in runs if y.get(f) == v) * 2 > len(own)}] if own else []
        ps = [new[words_of[id(x)][0]]["para"] for x in near if not x["cell"]]
        return tuple({f: v for f, v in (x[0] if x else {}).items() if all(y.get(f) == v for y in x)}
                     for x in (hands, ps))

    for p in paras:
        if id(p) not in fresh:
            continue
        loose = [n for n in words_of[id(p)] if n not in owed]
        if any(any(new[n]["hand"]) or new[n]["para"] for n in loose):
            hand, para = shared(p)
            for w, _ in came.get(id(p), ()):  # and a paragraph written again its own
                para.update(w["para"])
            for n in loose:
                if any(hand.get(f) != v for h in new[n]["hand"] for f, v in h.items()) or any(
                        para.get(f) != v for f, v in new[n]["para"].items() if f not in INDENTS):
                    return said(new[n], ", which words put in would take")
    return None


def checked(doc: dict, plan: "_Plan") -> None:
    """What every plan passes before it may be sent, whatever path made it: each request's shape proven
    (`unproven`), no two paragraphs of words left side by side that were not (`_paragraphs_joined`), and no
    formatting a person set lost (`_formatting_lost`). `push_b` sends no batch this did not pass (`_Plan.passed`)."""
    reqs = plan.requests()
    unproven(doc, reqs)
    if not plan.literal and _paragraphs_joined(doc, reqs):
        raise Whole("W2", "two paragraphs of words left side by side with no empty one between, which the export "
                          "reads as one")
    formatting_kept(doc, plan, reqs)


def _paragraphs_joined(doc: dict, requests: list[dict]) -> bool:
    """Whether a batch leaves more pairs of body paragraphs side by side than the gdoc had, each plain text, of words,
    with no empty one between: Google's export writes such a pair as one paragraph broken by a hard break, so the gdoc
    would not read as the md, whose paragraphs Google's import keeps apart (the every-case fuzz of a person's
    formatting, seed 7, trial 24593: a heading made a paragraph and put after a list item, the paragraph after the
    heading then right under it, which the closing check found after the write)."""
    def pairs(paras: list[dict]) -> int:
        body = [p for p in paras if not p["cell"]]
        plain = [p["named"] == "NORMAL_TEXT" and not p["item"] and any(c[0].strip() for c in p["all"][:-1])
                 and not _in_code_block(body, p) for p in body]
        return sum(x and y for x, y in zip(plain, plain[1:]))
    sent = _Sent(doc)
    before = pairs(sent.paras)
    try:
        return pairs(sent.apply(requests).paras) > before
    except (ValueError, IndexError, KeyError, StopIteration):
        return False


def formatting_kept(doc: dict, plan: "_Plan", reqs: list[dict]) -> None:
    if lost := _formatting_lost(doc, reqs) or _green_lost(doc, reqs) or _inner_link_lost(doc, reqs):
        raise Whole("formatting", lost)
    plan.passed = reqs


def _body_paras(doc: dict) -> list[dict]:
    paras: list[dict] = []
    _doc_paras(doc.get("body", {}).get("content", []), doc.get("lists", {}), paras)
    return [p for p in paras if p["cell"] is None]


def _gap(body: list[dict], start: int, end: int) -> int:
    """The body paragraphs that stand between two units, from index `start` to `end`: each empty, or spaces alone."""
    return sum(1 for p in body if start <= p["start"] < end)


def _next_start(D: list, k: int) -> float:
    """Where the Doc's unit after unit k starts in the body; past every index where there is none (a footnote's
    text, the Doc's units' last, has its own indexes)."""
    if k + 1 < len(D) and not D[k + 1]["paras"][0].get("footnote"):
        return D[k + 1]["paras"][0]["start"]
    return float("inf")


# Google drops the code mark U+E907 that `insertText` carries (the live run's B1: CB-001 F15 and F21, CB-028 F03, both
# runs; TX-566 raw, its import), so no request makes a code block: a new one waits for the literal form (PT-066's plan
# step 7)
NEW_CODE_BLOCK = ("a new code block, which no request makes: Google drops the code mark U+E907 an insert carries, "
                  "so the block would be lost")


def _rewrite_around_code(plan: _Plan, t: _Texts, blk: list[int], nb: int, na: int, cause: Whole, refuse) -> None:
    """A block whose file side holds a code block rewritten without making one (`NEW_CODE_BLOCK`): each of the file's
    code blocks keeps one of the gdoc's, its two marks left where they stand and the lines between them written as R6
    writes a code block's lines in place (`_code`), and each run of units between two of them, or between one and the
    block's edge, rewritten as a block of its own (`_rewrite_block`). The file's code blocks are paired with the gdoc's
    of the block in order, those that read the same first; a code block of the gdoc's left over is deleted whole with
    its run, which the rewrite does (B1 CB-023, CB-024); a code block of the file's left over, or one whose language
    the file changed, is refused."""
    b0, b1, a0, a1 = blk
    B, A = t.B, t.A
    E, D, pairs, of = t.placed()
    cb = [b for b in range(b0, b1) if B[b]["kind"][0] == "code"]
    ca = [a for a in range(a0, a1) if A[a]["kind"][0] == "code"]
    matched: list[tuple[int, int]] = []
    for tag, i1, i2, j1, j2 in matcher([t.rb[b] for b in cb], [t.ra[a] for a in ca]).get_opcodes():
        if tag == "equal":  # the same lines: the same block, its language changed or not
            matched += [(cb[i1 + n], ca[j1 + n]) for n in range(j2 - j1)]
        elif tag == "replace" and i2 - i1 == j2 - j1:
            for n in range(j2 - j1):  # other lines in the same place: the same block where its language is the
                if t.held_differs(cb[i1 + n], ca[j1 + n]) is not None:  # same; lines and language both other, a
                    refuse(NEW_CODE_BLOCK)  # new block (CB-001 F15: a paragraph joined to the fence after it)
                matched.append((cb[i1 + n], ca[j1 + n]))
        elif j2 > j1:
            refuse(NEW_CODE_BLOCK)
    if b1 > b0:
        es = [of.get(b) for b in range(b0, b1)]
        if None in es or es != list(range(es[0], es[0] + len(es))):
            refuse("the gdoc does not hold its units as the md does, one for one and in order")
    at_b, at_a = b0, a0
    for b, a in matched + [(b1, a1)]:
        if b > at_b or a > at_a:  # the run before this code block, as a block of its own
            _rewrite_block(plan, t, [at_b, b, at_a, a], nb, na, cause)
        if b < b1:
            if t.held_differs(b, a) is not None:
                refuse("a code block's language changed, which no request sets")
            k = of[b]
            if _cut(E, k, t.rb[b]):
                refuse("the gdoc holds a unit of it in two, the rest beside it, which the rewrite would leave")
            if t.rb[b] != t.ra[a]:
                plan.edits[k] = ((E[k]["kind"], reading(A[a])[1]), plan.held[k])
                n = len(plan.parts)
                try:
                    _code(plan, D[k], [x[0] for x in A[a]["tokens"]])
                except Whole as w:
                    refuse(w.what or str(w))
                reqs = [r for part in plan.parts[n:] for r in part[2]]
                p0 = D[k]["paras"]
                plan.kept_code.append({"name": _block_name([B[b]], False), "range": (p0[0]["start"], p0[-1]["end"]),
                                       "requests": reqs, "cause": cause, "footer": b0 >= nb and a0 >= na})
        at_b, at_a = b + 1, a + 1


def _delete_whole(plan: _Plan, t: _Texts, blk: list[int], cause: Whole, name: str, footer: bool, refuse) -> None:
    """A block deleted whole that holds a table, every row of it (the block takes every row of a table it touches):
    one delete, from its first paragraph or its first table's start, and no table cut. Where a paragraph stands last in
    it, that one is left, emptied, as `_rewrite_block` leaves one; where a table does, the empty paragraph Google holds
    after every table. Of the empty paragraphs then left, those Google's import would not hold go too, the ones after
    the block first: measured for a table and the empty paragraph after it (the live run's E2 `table deleted`, both
    runs) and for a whole body that holds a table (TB-001, TB-558 raw D44); `proven` holds any other place."""
    b0, b1, a0, _ = blk
    E, D, pairs, of = t.placed()
    body = _body_paras(plan.doc)
    es = [of.get(b) for b in range(b0, b1)]
    if None in es or es != list(range(es[0], es[0] + len(es))):
        refuse("the gdoc does not hold its units as the md does, one for one and in order")
    for k in es:
        for p in D[k]["paras"]:
            if p.get("footnote") or "footnoteReference" in p["objects"]:
                refuse("it holds a footnote, whose text one batch cannot write again")
    first, last = D[es[0]], D[es[-1]]
    table = all(D[k]["kind"] == "row" for k in es) and len({D[k]["paras"][0]["cell"][0] for k in es}) == 1
    if not (table or b0 == 0 and a0 == 0 and not t.A):  # a paragraph's range that takes a table with it reads as any
        refuse("a table deleted with what stands beside it, which no request is measured doing but for a whole gdoc")
    if table and (b1 >= len(t.B) or D[es[-1] + 1]["kind"] != "para"):  # as E2's: before a code block the delete
        refuse("a table deleted before what is no paragraph, which no request is measured doing")  # is refused
    if last["kind"] == "code" and len(last["paras"][-1]["chars"]) > 1 or first["paras"][0].get("mark"):
        refuse("its code block's closing mark shares a paragraph with the heading after it")
    stays = last["paras"][-1]  # emptied, it keeps its own style: a heading's reads as an empty heading
    if last["kind"] != "row" and (stays["named"] != "NORMAL_TEXT" or stays["list"] or stays["quote"] or
                                  _paragraph_by_hand(stays)):
        refuse("the gdoc's last paragraph, which a delete leaves empty, is no plain paragraph")
    at = first["paras"][0]["cell"][0] if first["kind"] == "row" else first["paras"][0]["start"]
    end = last["paras"][-1]["end"] + (1 if last["kind"] == "row" else -1)
    prev_end = D[es[0] - 1]["paras"][-1]["end"] if es[0] > 0 else 0
    before = [p for p in body if prev_end <= p["start"] < at]
    after = [p for p in body if last["paras"][-1]["end"] <= p["start"] < _next_start(D, es[-1])]
    before_u = t.B[b0 - 1] if b0 > 0 else None
    after_u = t.A[a0] if a0 < len(t.A) else None
    want = 1 if after_u is None else int(after_u["kind"][0] in ("code", "row")) if before_u is None else \
        int(_import_gap(before_u, after_u))
    extra = len(before) + len(after) + (last["kind"] != "row") - want
    fwd = min(extra, len(after) - (after_u is None))  # the Doc's last paragraph stays
    if extra < 0 or extra - max(fwd, 0) > len(before):
        refuse("deleting it whole would leave an empty paragraph Google's import of the md does not hold")
    if fwd > 0:
        end = after[fwd - 1]["end"] - (last["kind"] != "row")
    if extra > max(fwd, 0):
        at = before[-(extra - max(fwd, 0))]["start"]
    reqs = [{"deleteContentRange": {"range": {"startIndex": at, "endIndex": end}}}]
    for k in es:
        plan.edits[k] = None
    plan.add(at, reqs)
    plan.blocks.append({"name": name, "range": (at, end), "requests": reqs, "cause": cause, "footer": footer})


def _header_reading(a: dict) -> tuple:
    """A table's first row as the closing check reads it back: Google holds every word of it bold and its export says
    none, so a bold the file gives one is not read there."""
    kind, tokens = reading(a)
    return kind, tuple((x, styles - {"strong"}, link) for x, styles, link in tokens)


def _new_table(plan: _Plan, t: _Texts, blk: list[int], cause: Whole, name: str, footer: bool, refuse) -> None:
    """A table the file put in between two paragraphs, as the live run's E2 made one (`table made`, both runs): at the
    one empty paragraph between them `insertTable`, which leaves an empty one after the table too, as Google's import
    does; each cell's words, the last cell first, so no index moves; bold on the first row's, then each word's own
    styles. Anywhere else no table was measured being made. Its first row is no header row to the gdoc, as the
    import's is (`pinTableHeaderRows`), since the one step that sent that request is none of the rule's, and its cells
    hold explicit defaults the import leaves out (E2 against E3). Since PT-059 also between a plain paragraph and the
    footer's heading label (`_label_next`), at the one empty paragraph between them, the same requests, which the
    live run's stage 9 measures."""
    b0, _, a0, a1 = blk
    E, D, pairs, of = t.placed()
    new = t.A[a0:a1]
    starts = [n for n, a in enumerate(new) if len(a.get("src") or []) > 1]
    e = of.get(b0 - 1) if b0 > 0 else None
    plain = ("para", "", "", 0, 0)
    label = e is not None and of.get(b0) == e + 1 and a1 == len(t.A) - 4 and _ends_in_footer(t.A) and \
        t.A[a1]["kind"][0] == "heading" and _label_next(D[e + 1], plan.doc)
    if e is None or not a0 or a1 >= len(t.A) or b0 >= len(t.B) or of.get(b0) != e + 1 or \
            (t.A[a0 - 1]["kind"], plain if label else t.A[a1]["kind"]) != (plain, plain):
        refuse("a new table that does not stand between two plain paragraphs, where no request is measured making one")
    gap = [p for p in _body_paras(plan.doc) if D[e]["paras"][-1]["end"] <= p["start"] < _next_start(D, e)]
    if any(D[k]["kind"] != ("heading" if label and k == e + 1 else "para") or D[k].get("literal") for k in (e, e + 1)) \
            or len(gap) != 1 or gap[0]["chars"] or starts != [0]:
        refuse("a new table that does not stand between two plain paragraphs, where no request is measured making one")
    cells: list[list] = []
    for a, h in zip(new, t.ha[a0:a1]):
        if h[0] and set(h[0][1]) != {"left"}:
            refuse("a new table with a column's alignment, which no request is proven to set")
        if h[2] or h[3]:
            refuse("an image in a new table, or white space at a cell's edge, which no request is proven to write")
        try:
            cells.append(_new_cells(a, h))
        except Whole as w:
            refuse(w.what or w.key)
    cols = len(cells[0])
    if not cols or any(len(r) != cols for r in cells):
        refuse("a new table whose rows do not have the same number of cells")
    at = gap[0]["start"]
    reqs: list[dict] = [{"insertTable": {"rows": len(cells), "columns": cols, "location": {"index": at}}}]
    reqs += _fill([(at + 3 + r * (1 + 2 * cols) + 1 + 2 * c, cells[r][c], frozenset())
                   for r in range(len(cells)) for c in range(cols)], cols)
    plan.added[e] = [*plan.added.get(e, []), *[(_header_reading(a) if not n else reading(a), (h[0], h[1], (), ()))
                                                for n, (a, h) in enumerate(zip(new, t.ha[a0:a1]))]]
    plan.add(at, reqs)
    plan.blocks.append({"name": name, "range": (at, at), "requests": reqs, "cause": cause, "footer": footer})


def _first_item_apart(plan: _Plan, t: _Texts, blk: list[int], cause: Whole, name: str, footer: bool) -> bool:
    """A list whose first item alone the file gave another list's character or number, its words as they were, the
    rest left as it is: the item's bullet taken off, then one of its own made, so no item that shares the list's id,
    in this list or in another, changes with it (the live run's E2 `first item numbered` and `first item another
    bullet`, both runs: the gdoc reads as the file; made over an item that still had its bullet,
    `createParagraphBullets` changed every item of the id, E2 `numbered`). False for any other block."""
    b0, b1, a0, a1 = blk
    E, D, pairs, of = t.placed()
    us = t.B[b0:b1] + t.A[a0:a1]
    if b1 - b0 != a1 - a0 or b1 - b0 < 2 or any(u["kind"][0] != "item" or u["kind"][2] or u["kind"][3] or
                                                 u["kind"][4] > 1 for u in us):
        return False
    old, new = t.hb[b0], t.ha[a0]
    preset = {"*": "BULLET_DISC_CIRCLE_SQUARE", ".": "NUMBERED_DECIMAL_ALPHA_ROMAN"}.get(new[0][1])
    if preset is None or t.rb[b0][1] != t.ra[a0][1] or old[0][1] == new[0][1] or new[0][2] not in (None, 1) or \
            new[0][3:] != (False,) or old[1:] != new[1:] or any(
                t.rb[b0 + n] != t.ra[a0 + n] or t.hb[b0 + n][1:] != t.ha[a0 + n][1:] or
                t.hb[b0 + n][0][:2] != t.ha[a0 + n][0][:2] or t.ha[a0 + n][0][2] is not None or
                t.hb[b0 + n][0][3:] != t.ha[a0 + n][0][3:] for n in range(1, b1 - b0)):
        return False
    es = [of.get(b) for b in range(b0, b1)]
    if None in es or es != list(range(es[0], es[0] + len(es))) or len(D[es[0]]["paras"]) != 1:
        return False
    p = D[es[0]]["paras"][0]
    if p["objects"] or not p["chars"] or E[es[0]]["kind"][2] or _paragraph_by_hand(p):
        return False
    rng = {"startIndex": p["start"], "endIndex": p["end"]}
    reqs = [{"deleteParagraphBullets": {"range": dict(rng)}},
            {"updateParagraphStyle": {"range": dict(rng), "paragraphStyle": {}, "fields": ",".join(RESET_PARAGRAPH)}},
            {"createParagraphBullets": {"range": dict(rng), "bulletPreset": preset}}]
    plan.edits[es[0]] = (reading(t.A[a0]), (new[0], *plan.held[es[0]][1:]))
    plan.add(p["start"], reqs)
    plan.blocks.append({"name": name, "range": (p["start"], p["end"]), "requests": reqs, "cause": cause,
                        "footer": footer})
    return True


def _rewrite_rows(plan: _Plan, t: _Texts, blk: list[int], cause: Whole, name: str, footer: bool, refuse) -> None:
    """A table's rows written where `plan_b` has no proven request, by those it has: of the rows from the first that
    differs to the last, as many as both sides have have their words changed in place, in order, whichever rows they
    were, and the rest are put in below them or deleted above them (`_new_rows`, `_delete`). So a row goes in right
    under the header, or the last row goes, by one row beside it written again: no request was measured there. No row
    so written holds what a person set on it, or an image, which would then stand beside other words; what they set on
    words is `_formatting_lost`'s to keep. Its comments are carried, as any rewritten block's."""
    b0, b1, a0, a1 = blk
    E, D, pairs, of = t.placed()
    es = [of.get(b) for b in range(b0, b1)]
    if not _heads(t.B[b0:b1]) == [0] == _heads(t.A[a0:a1]):
        refuse("a table's header or rows of more than one table changed with the number of rows")
    if None in es or es != list(range(es[0], es[0] + len(es))):
        refuse("the gdoc does not hold its rows as the md does, one for one and in order")
    if what := t.held_differs(b0, a0):
        refuse(f"{what} changed with the number of rows or their order")

    def same(b: int, a: int) -> bool:
        return t.rb[b] == t.ra[a] and t.hb[b] == t.ha[a]

    (lo_b, lo_a), (hi_b, hi_a) = (b0 + 1, a0 + 1), (b1, a1)
    while lo_b < hi_b and lo_a < hi_a and same(lo_b, lo_a):
        lo_b, lo_a = lo_b + 1, lo_a + 1
    while lo_b < hi_b and lo_a < hi_a and same(hi_b - 1, hi_a - 1):
        hi_b, hi_a = hi_b - 1, hi_a - 1
    if lo_b == hi_b or lo_a == hi_a:  # rows put in or deleted alone: with the row after them, or before
        if hi_b < b1:
            hi_b, hi_a = hi_b + 1, hi_a + 1
        elif lo_b > b0 + 1:
            lo_b, lo_a = lo_b - 1, lo_a - 1
        else:
            refuse("no row of it but the header stands before and after the change, and no request is measured there")
    gone = max((hi_b - lo_b) - (hi_a - lo_a), 0)
    both = [(lo_b + gone + n, lo_a + n) for n in range(hi_b - lo_b - gone)]
    # the rows the md's change pairs one for one (`_row_ops`): one of them written again keeps its own words
    paired = {(i1 + n, j1 + n) for tag, i1, i2, j1, j2 in t.ops if tag in ("equal", "replace") and i2 - i1 == j2 - j1
              for n in range(i2 - i1)}
    # (`_rows_lost` and `_rows_moved` hold every batch to the same; this names the block, and refuses before a plan)
    moved = [*range(lo_b, lo_b + gone), *(b for b, a in both if not same(b, a) and (b, a) not in paired)]
    for b in moved:
        cells = D[of[b]]["paras"]
        if hand := sorted(_row_own(plan.looks, *cells[0]["cell"][:2])):
            refuse(f"a row of it would be deleted or written again with another row's words, and it has "
                   f"{', '.join(hand)} set in the gdoc")
    paras: list[dict] = []  # a row deleted or written again for another moves its words' formatting to another row:
    _doc_paras(plan.doc["body"]["content"], plan.doc.get("lists", {}), paras)  # unless all its body rows have the same
    start = D[of[b0]]["paras"][0]["cell"][0]
    hands = {json.dumps(_set_by_hand(ts), sort_keys=True) for p in paras if p["cell"] and p["cell"][0] == start and
             p["cell"][1] for ts in (*p["raw"], p["newline"])}
    for b in moved:
        if len(hands) > 1 and any(_set_by_hand(ts) for p in D[of[b]]["paras"] for ts in (*p["raw"], p["newline"])):
            refuse("a row of it would be deleted or written again with another row's words, and its words have "
                   "formatting set in the gdoc")
    if any(t.hb[b][2:] != t.ha[a][2:] for b, a in both):
        refuse("white space at a cell's edge, or an image, in a row it would write again")
    first = len(plan.parts)
    try:
        if not same(b0, a0):
            _change(plan, of[b0], E[of[b0]], D[of[b0]], t.A[a0], {"block": True}, t.B[b0], t.ha[a0])
        for b in range(lo_b, lo_b + gone):
            _delete(plan, of[b], D[of[b]], 0)
        for b, a in both:
            _change(plan, of[b], E[of[b]], D[of[b]], t.A[a], {"block": True}, t.B[b], t.ha[a])
        if both[-1][1] + 1 < hi_a:
            _new_rows(plan, D, of[hi_b - 1], t.A[both[-1][1] + 1:hi_a], t.ha[both[-1][1] + 1:hi_a])
    except Whole as w:
        refuse(w.what or w.key)
    # in place, so a code span's green is `_span_colors`'s, and a refusal names the block by `kept_code`
    reqs = [r for _, _, part in plan.parts[first:] for r in part]
    plan.kept_code.append({"name": name, "cause": cause, "footer": footer, "requests": reqs})
    cut = [(D[of[b]]["paras"][0]["start"], D[of[b]]["paras"][-1]["end"]) for b in range(lo_b, lo_b + gone)]
    cut += [tuple(r["deleteContentRange"]["range"].values()) for r in reqs if "deleteContentRange" in r]
    plan.blocks.append({"name": name, "range": (D[of[lo_b]]["paras"][0]["start"], D[of[hi_b - 1]]["paras"][-1]["end"]),
                        "cut": cut,  # the comments on these words alone are carried: any other stands where it was
                        "requests": [], "cause": cause, "footer": footer})


def _rewrite_items(plan: _Plan, t: _Texts, blk: list[int], cause: Whole, name: str, footer: bool, refuse) -> bool:
    """A block of one flat list's items, before and after, rewritten inside the list it is in: the items the edit
    changed deleted and written again, none of the others touched, no bullet taken off or made, since every paragraph
    an insert makes inside an item takes its bullet, its indent and its spacing (every recorded new item). So the
    items left alone keep every field, and those written keep their list, its character as the gdoc shows it (a
    preset's arrow stands for `-` else) and its numbers' start. False where the block is none such, or holds what a
    person set on one item alone, or a request of it is not proven: the block is then rewritten whole."""
    b0, b1, a0, a1 = blk
    B, A = t.B, t.A
    E, D, pairs, of = t.placed()
    if any(u["kind"][0] != "item" or u["kind"][2] not in ("", "open") or u["kind"][3] or u["kind"][4] > 1
           for u in B[b0:b1] + A[a0:a1]):
        return False
    es = [of.get(b) for b in range(b0, b1)]
    if None in es or es != list(range(es[0], es[0] + len(es))) or any(_cut(E, of[b], t.rb[b]) for b in range(b0, b1)):
        return False

    def same(b: int, a: int) -> bool:
        return t.rb[b] == t.ra[a] and t.hb[b] == t.ha[a]

    if t.rb[b0][0] != t.ra[a0][0] or t.hb[b0][0] != t.ha[a0][0]:  # the first: its character, number and blank line
        return False
    family = t.hb[b0][0][1]
    lo, hi = (b0, a0), (b1, a1)
    while b0 < b1 and a0 < a1 and same(b0, a0):
        b0, a0 = b0 + 1, a0 + 1
    while b1 > b0 and a1 > a0 and same(b1 - 1, a1 - 1):
        b1, a1 = b1 - 1, a1 - 1
    if b0 == b1 or a0 == a1:  # items put in or taken out alone: with the item before them, or after
        if b0 > lo[0]:
            b0, a0 = b0 - 1, a0 - 1
        elif b1 < hi[0]:
            b1, a1 = b1 + 1, a1 + 1
        else:
            return False
    first_h = (t.hb[b0][0], t.ha[a0][0])
    if first_h[0] != first_h[1] or any(h[0] != ("item", family, None, False) for h in
                                       t.hb[b0 + 1:b1] + t.ha[a0 + 1:a1]) or first_h[0][1] != family or \
            any(h[2] or h[3] for h in t.hb[b0:b1] + t.ha[a0:a1]):
        return False
    old = [D[of[b]]["paras"][0] for b in range(b0, b1)]
    if any(E[of[b]]["kind"][2] not in ("", "open") or len(D[of[b]]["paras"]) != 1 for b in range(b0, b1)) or \
            any(q["objects"] or not q["chars"] or not q["bullet"] or q["named"] != "NORMAL_TEXT" for q in old) or \
            any(p["end"] != q["start"] for p, q in zip(old, old[1:])) or \
            any((q["bullet"], q["style"]) != (old[-1]["bullet"], old[-1]["style"]) for q in old):
        return False
    paras = _block_paras(A[a0:a1], [(("item", family, None, False), *h[1:]) for h in t.ha[a0:a1]], refuse)
    if any(not p["chars"] for p in paras):
        return False
    if (_paragraph_by_hand(old[-1]) or _set_by_hand(old[-1]["bullet"].get("textStyle") or {})) and \
            len(paras) != len(old):  # an item put in would take what a person set on the one it is put in at
        return False
    _put_colors(old, paras)
    at = old[0]["start"]
    text: list[str] = []
    spans = []
    for n, p in enumerate(paras):
        text += ["\n"] if n else []
        spans.append((at + len(text), p))
        text += [c[0] for c in p["chars"]]
    rng = {"startIndex": at, "endIndex": at + len(text)}
    reqs = [{"deleteContentRange": {"range": {"startIndex": at, "endIndex": old[-1]["end"] - 1}}},
            {"insertText": {"location": {"index": at}, "text": _plain(text)}}]
    if old[0]["raw"][0]:  # the style of the first character deleted, which the new words take (`_rewrite_block`)
        reqs += [{"updateTextStyle": {"range": dict(rng), "textStyle": dict(style), "fields": field}}
                 for field, style in UNSTYLE_FIELDS.values()]
        reqs.append({"updateTextStyle": {"range": dict(rng), "textStyle": {}, "fields": ",".join(RESET_TEXT)}})
    for s, p in spans:
        reqs += _color_requests(s, p["colors"]) + _style_requests(s, p["chars"])
    if not all(proven(x) for x in request_shapes(plan.doc, reqs)):
        return False
    for b in range(b0, b1):
        plan.edits[of[b]] = None
    e1 = of[b1 - 1]
    plan.added[e1] = [*plan.added.get(e1, []), *[(reading(a), (h[0], h[1], (), ()))
                                                 for a, h in zip(A[a0:a1], t.ha[a0:a1])]]
    plan.add(at, reqs)
    plan.blocks.append({"name": name, "range": (at, old[-1]["end"]), "requests": reqs, "cause": cause,
                        "footer": footer})
    return True


def _block_label(t: _Texts, blk: list[int], nb: int, na: int) -> tuple[str, bool]:
    """A block's name as a refusal says it, and whether it is the footer's own block."""
    b0, b1, a0, a1 = blk
    name = _block_name(t.B[b0:b1], False) if b1 > b0 else _block_name(t.A[a0:a1], True)
    return name, b0 >= nb and a0 >= na and (b1 > b0 or a1 > a0)


def _rewrite_block(plan: _Plan, t: _Texts, blk: list[int], nb: int, na: int, cause: Whole) -> None:
    """One block rewritten by one part of the batch (PD-006, "The rewrite"): the Doc's paragraphs of the block's
    units deleted from the first one's start to just before the last one's newline, never a paragraph break at its
    edge; the file's units inserted there as Google's import makes them (`_block_paras`); each paragraph's named
    style and bullets set; each text style field taken off and then put on its runs. A block with no unit of the
    Doc's is put in after the Doc's unit before it, or first in the Doc before the one after it. The closing check
    then holds the block's units as the file's. Raises Refusal for what one batch cannot write."""
    b0, b1, a0, a1 = blk
    B, A = t.B, t.A
    E, D, pairs, of = t.placed()
    name, footer = _block_label(t, blk, nb, na)

    def refuse(reason: str):
        raise Refusal(name, reason, cause, footer)

    if not (b1 <= nb and a1 <= na or b0 >= nb and a0 >= na):
        refuse("its range would reach the footer, which is a block of its own")
    if any(D[of[b]].get("literal") for b in range(max(b0 - 1, 0), min(b1 + 1, len(B))) if b in of):
        refuse("it holds a block in its literal form, or the paragraph one is joined to, or stands right beside "
               "one, which no request is measured rewriting")
    if any(A[a]["kind"][0] == "code" for a in range(a0, a1)):
        return _rewrite_around_code(plan, t, blk, nb, na, cause, refuse)
    if b1 > b0 and a1 > a0 and (_first_item_apart(plan, t, blk, cause, name, footer) or
                                _rewrite_items(plan, t, blk, cause, name, footer, refuse)):
        return
    new = A[a0:a1]
    if not new and any(u["kind"][0] == "row" for u in B[b0:b1]):
        return _delete_whole(plan, t, blk, cause, name, footer, refuse)
    if new and all(u["kind"][0] == "row" for u in B[b0:b1] + new):
        return (_new_table if b0 == b1 else _rewrite_rows)(plan, t, blk, cause, name, footer, refuse)
    paras = _block_paras(new, t.ha[a0:a1], refuse)
    body = _body_paras(plan.doc)

    def unit_paras(k: int) -> list[dict]:
        du = D[k]
        if du["kind"] == "row":
            refuse("it holds a table, which no request is proven to rewrite yet")
        for p in du["paras"]:
            if p.get("footnote") or "footnoteReference" in p["objects"]:
                refuse("it holds a footnote, whose text one batch cannot write again")
            if [x for x in p["objects"] if x != "horizontalRule"]:
                refuse("it holds an image")
            if p["quote"] and (new or p is D[e1]["paras"][-1]):  # one deleted with its break needs no indent set
                refuse("it holds a quote, whose indent no request is proven to set")
        return du["paras"]

    before_u = A[a0 - 1] if a0 > 0 else None
    after_u = A[a1] if a1 < len(A) else None
    if b1 > b0:
        es = [of.get(b) for b in range(b0, b1)]
        if None in es or es != list(range(es[0], es[0] + len(es))):
            refuse("the gdoc does not hold its units as the md does, one for one and in order")
        e0, e1 = es[0], es[-1]
        for k in (e0 - 1, e1 + 1):
            if 0 <= k < len(E) and k not in pairs:
                refuse("a unit of the gdoc beside it stands for none of the md's")
        if any(_cut(E, of[b], t.rb[b]) for b in range(b0, b1)):
            refuse("the gdoc holds a unit of it in two, the rest beside it, which the rewrite would leave")
        for k in range(e0, e1 + 1):
            unit_paras(k)
            if E[k]["kind"][0] == "item" and E[k]["kind"][2] not in ("", "open") and \
                    any(reading(a) == reading(E[k]) for a in new):
                refuse("a ticked box, which one batch cannot write again")
        first, last = D[e0]["paras"][0], D[e1]["paras"][-1]
        if D[e1]["kind"] == "code" and len(last["chars"]) > 1:
            refuse("its code block's closing mark shares a paragraph with the heading after it")
        prev_end = D[e0 - 1]["paras"][-1]["end"] if e0 > 0 else 0
        gap_before, gap_after = _gap(body, prev_end, first["start"]), _gap(body, last["end"], _next_start(D, e1))
        lead = before_u is not None and bool(paras) and gap_before == 0 and _import_gap(before_u, new[0])
        trail = after_u is not None and bool(paras) and gap_after == 0 and _import_gap(new[-1], after_u)
        mode, at, anchor, gone = "replace", first["start"], e1, range(e0, e1 + 1)
    else:  # no unit of the Doc's in it: new units alone
        e = of.get(b0 - 1) if b0 > 0 else None
        nk = e + 1 if e is not None else 0  # the Doc's unit after them
        if b0 > 0 and e is None or b0 < len(B) and of.get(b0) != nk:
            refuse("the gdoc does not hold the units around it as the md does")
        gone = range(0)
        if e is not None and not D[e]["paras"][-1].get("footnote") and D[e]["paras"][-1]["cell"] is None:
            p = unit_paras(e)[-1]  # after the unit before them, at its last paragraph's end
            if D[e]["kind"] == "code" and len(p["chars"]) > 1:
                refuse("the code block before it shares its closing mark's paragraph with a heading")
            lead = _import_gap(before_u, new[0])
            trail = after_u is not None and _gap(body, p["end"], _next_start(D, e)) == 0 and \
                _import_gap(new[-1], after_u)
            mode, at, anchor = "after", p["end"] - 1, e
        elif nk < len(D) and after_u is not None and b0 < nb and not D[nk]["paras"][0].get("footnote"):
            q = unit_paras(nk)[0]  # first in the Doc, or after a table: before the unit after them
            if q.get("mark") or q["cell"] is not None or q["chars"][:1] and q["chars"][0][0] == CODE_MARK:
                refuse("no paragraph of the gdoc stands beside it that a block may write at")
            lead = before_u is not None and _import_gap(before_u, new[0])
            trail = _import_gap(new[-1], after_u)
            mode, at, anchor = "before", q["start"], (e if e is not None else -1)
        else:
            refuse("no paragraph of the gdoc stands beside it that a block may write at")
    _put_colors([p for b in range(b0, b1) if D[of[b]]["kind"] in ("para", "heading", "item")
                 for p in D[of[b]]["paras"]], paras)
    host = D[e1]["paras"][-1] if mode == "replace" else p if mode == "after" else q  # the new text stands in it
    taken = [k for k in _paragraph_by_hand(host) if k not in RESET_PARAGRAPH or k == "direction"]
    if taken:  # no request of the rewrite takes them off (a direction: the live run's resets left it, both runs)
        refuse(f"the paragraph its text would be put in has formatting set in the gdoc ({', '.join(taken)}), which the "
               f"new text would take")
    if mode == "replace" and paras and any(not _words_at(x["chars"]) and _paragraph_by_hand(x) for x in body
                                           if first["start"] <= x["start"] < last["end"]):
        refuse("an empty paragraph inside it has formatting set in the gdoc, which no request is proven to put back")
    empty = {"chars": [], "named": "NORMAL_TEXT", "list": None}
    paras = ([empty] if lead else []) + paras + ([empty] if trail else [])
    end_at = None
    if not paras:  # every unit of the block deleted: its last paragraph left empty, made a plain one (M3)
        paras = [empty]
        if mode == "replace":  # and where the gdoc holds empty paragraphs beside it, the delete takes as many of
            # them as Google's import would not hold, those before it and then those after it, so the emptied one
            # stands for them (the live run's B8 CB-024 F22: a code block deleted first in the gdoc, before a code
            # block, left two empty paragraphs where the import of the file has one). `want`: the import's empty
            # paragraphs between the units beside the block, one first in a gdoc that opens with a code block or a
            # table; a block last in the gdoc leaves its emptied paragraph, the gdoc's last, which no delete takes
            # (PD-006, M3). Where the count cannot be met, the import holding none between two code blocks or before
            # a heading, the rewrite is refused, not left with an empty paragraph the import does not hold (gate
            # round 1 of plan step 6, finding 4)
            want = 1 if after_u is None else int(after_u["kind"][0] in ("code", "row")) if before_u is None else \
                int(_import_gap(before_u, after_u))
            back = min(gap_before, max(gap_before + 1 + gap_after - want, 0))
            fwd = min(gap_after, max(gap_before + 1 + gap_after - want - back, 0))
            if gap_before + 1 + gap_after - back - fwd != want:
                refuse("deleting it whole would leave an empty paragraph Google's import of the md does not hold")
            if back:
                at = [p for p in body if prev_end <= p["start"] < first["start"]][-back]["start"]
            if fwd:
                end_at = [p for p in body if last["end"] <= p["start"] < _next_start(D, e1)][fwd - 1]["end"] - 1
    # What the new text takes from the gdoc where it goes in (R6, "Styles of new words"; tests/test_docmodel.py, held to
    # every recorded insert): each new paragraph the style and the bullet of the one the insert stands in, `host`, and
    # the words the style of the first character deleted, or of the one beside them. What takes nothing off is not
    # sent: a named style they have already, a bullet, an indent or a word's style there is none of
    beside = (D[e0]["paras"][0]["raw"][:1] if mode == "replace" else p["raw"][-1:] if mode == "after" else
              q["raw"][:1])
    bare_words = bool(beside) and not any(beside)
    bare_paras = not any(_says_something(v) for k, v in host["style"].items() if k not in ("namedStyleType",
                                                                                           "headingId"))
    # The text: the paragraphs joined by newlines; where it goes, and where its first paragraph then starts
    text: list[str] = []
    offs = []
    for n, p in enumerate(paras):
        if n:
            text.append("\n")
        offs.append(len(text))
        text += [c[0] for c in p["chars"]]
    reqs: list[dict] = []
    if mode == "replace":
        end = D[e1]["paras"][-1]["end"] - 1 if end_at is None else end_at
        if end > at:
            reqs.append({"deleteContentRange": {"range": {"startIndex": at, "endIndex": end}}})
        if text:
            reqs.append({"insertText": {"location": {"index": at}, "text": _plain(text)}})
        base, lo, hi = at, at, end + 1
    elif mode == "after":
        reqs.append({"insertText": {"location": {"index": at}, "text": _plain(["\n"] + text)}})
        base, lo, hi = at + 1, at, at
    else:
        reqs.append({"insertText": {"location": {"index": at}, "text": _plain(text + ["\n"])}})
        base, lo, hi = at, at, at
    spans = [(base + o, p) for o, p in zip(offs, paras)]  # each paragraph's start after the insert
    whole = {"startIndex": spans[0][0], "endIndex": spans[-1][0] + len(spans[-1][1]["chars"]) + 1}
    for s, p in spans:  # 3: each paragraph's named style; every other paragraph field the writer never sets back to
        if p["named"] == host["named"] == "NORMAL_TEXT":
            continue
        reqs.append({"updateParagraphStyle": {"range": {"startIndex": s, "endIndex": s + len(p["chars"]) + 1},
                                              "paragraphStyle": {"namedStyleType": p["named"]},
                                              "fields": "namedStyleType"}})
    # its bullets: taken off every new paragraph, which took the bullet of the one the text went into, then made
    # afresh for each run of one list's items, so no list of the Doc's is given the run's preset (a footer after a
    # list: its items were the body's list's)
    if host["list"]:
        reqs.append({"deleteParagraphBullets": {"range": dict(whole)}})
    if host["list"] or not bare_paras:
        # after it, since the reference says it keeps a nesting level as indent at each paragraph's start
        reqs.append({"updateParagraphStyle": {"range": dict(whole), "paragraphStyle": {},  # its default, a field in
                                              "fields": ",".join(RESET_PARAGRAPH)}})  # the mask with no value
    k = 0
    while k < len(spans):
        j = k + 1
        while j < len(spans) and spans[j][1]["list"] == spans[k][1]["list"]:
            j += 1
        lst = spans[k][1]["list"]
        if lst:
            reqs.append({"createParagraphBullets": {"range": {
                "startIndex": spans[k][0], "endIndex": spans[j - 1][0] + len(spans[j - 1][1]["chars"]) + 1},
                "bulletPreset": lst[0]}})
        k = j
    for name_, (field, style) in () if bare_words else UNSTYLE_FIELDS.items():
        # 4: each field taken off its words, a heading's bold left
        # to the heading's named style, which Google's import leaves it to (the export writes it so); one request a
        # run of paragraphs, the empty ones between them in it
        kept = [not (name_ == "strong" and p["named"] != "NORMAL_TEXT") for _, p in spans]
        k = 0
        while k < len(spans):
            if not (kept[k] and spans[k][1]["chars"]):
                k += 1
                continue
            j = k
            while j + 1 < len(spans) and kept[j + 1]:
                j += 1
            while not spans[j][1]["chars"]:
                j -= 1
            reqs.append({"updateTextStyle": {"range": {"startIndex": spans[k][0], "endIndex": spans[j][0] + len(
                spans[j][1]["chars"])}, "textStyle": dict(style), "fields": field}})
            k = j + 1
    if not bare_words and whole["endIndex"] - 1 > whole["startIndex"]:
        # and every text field the writer never sets, back to its
        reqs.append({"updateTextStyle": {"range": {"startIndex": whole["startIndex"],  # default, over all its text
                                                   "endIndex": whole["endIndex"] - 1},
                                         "textStyle": {}, "fields": ",".join(RESET_TEXT)}})
    for s, p in spans:  # and put on its runs, a colour first
        reqs += _color_requests(s, p.get("colors", []))
        reqs += _style_requests(s, p["chars"])
    for k in gone:
        plan.edits[k] = None
    plan.added[anchor] = [*plan.added.get(anchor, []),
                          *[(reading(a), (h[0], h[1], (), ())) for a, h in zip(new, t.ha[a0:a1])]]
    plan.add(at, reqs)
    plan.blocks.append({"name": name, "range": (lo, hi), "requests": reqs, "cause": cause, "footer": footer})


# A test's switch, not an option: nothing in md2gdoc sets it and no command line, environment variable or config file
# reaches it. tests/roundtrip/live.py turns it off for the live run of PT-066's plan step 5 alone, in its own process,
# so a block rewrite's batch is sent as planned and Google's answer measured; on, a block rewrite holding a request
# `proven` does not hold is refused, as every user's run is.
BLOCK_GUARD = True


def plan_blocks(doc: dict, export: str, before: str | _Apart, after: str | _Apart, cfg: dict, why: Whole,
                footers: tuple[bool, bool]) -> _Plan:
    """The file's change written by PD-006's order, where `plan_b` raised `why` for it as a whole: each change written
    in place where it alone can be, by proven requests; the others, each with every change it touches, by the
    rewrite of the smallest block that holds them (`_smallest_blocks`, `_rewrite_block`); all in one batch, whose
    requests must all be proven (`proven`). Raises Refusal where a block cannot be rewritten or its requests are
    not proven; the footer, added or taken away (`footers`, the Doc's and the file's), is a block of its own."""
    t = _Texts(doc, export, before, after)
    try:
        E, D, pairs, of = t.placed()
    except Whole as w:
        raise Refusal("the gdoc", "md2gdoc cannot tell which of the gdoc's paragraphs hold the edit", w) from None
    nb, na = t.nb, t.na
    every = _changes_of(t)
    if not every:
        raise Refusal("the gdoc", "md2gdoc finds no unit of the md's that changed, so no block to rewrite", why)
    failed: dict = {}
    for c in every:
        if footers[0] != footers[1] and (c[1] > nb or c[3] > na or c[0] >= nb and c[2] >= na):
            failed[c] = why  # the footer created or taken away: its block, never requests in place
            continue
        try:
            part = plan_b(doc, export, before, after, cfg, only={c}, texts=t)
            if part is not None:
                checked(doc, part)
        except Whole as w:
            failed[c] = w
    if not failed:  # each change alone goes in place, together they do not: one by its block and the others in
        # place, the first such that is written (the last row of a table deleted and a paragraph put in after it:
        # each in place alone since the fourth live run proved the row's delete, together hole W2, and the
        # paragraph's block alone needs an insert no run sent there, where the table's block writes both); else
        # each by its block
        for c in every:
            try:
                return _blocks_planned(doc, export, before, after, cfg, why, t, E, every, {c: why})
            except (Refusal, Whole):
                continue
        failed = {c: why for c in every}
    return _blocks_planned(doc, export, before, after, cfg, why, t, E, every, failed)


def _blocks_planned(doc: dict, export: str, before, after, cfg: dict, why: Whole, t: "_Texts", E: list, every: list,
                    failed: dict) -> "_Plan":
    """`plan_blocks`'s plan once it knows which changes are not written in place (`failed`): their blocks rewritten,
    the others in place, the guards and the check over the whole batch."""
    nb, na = t.nb, t.na
    while True:
        blocks = _smallest_blocks(t, every, list(failed), nb, na)
        inside = {c for c in every for b in blocks if b[0] <= c[0] and c[1] <= b[1] and b[2] <= c[2] and c[3] <= b[3]}
        rest = {c for c in every if c not in inside}
        try:
            plan = plan_b(doc, export, before, after, cfg, only=rest, texts=t) if rest else None
        except Whole as w:
            failed.update({c: w for c in rest})
            continue
        break
    plan = plan if plan is not None else _Plan(E, doc)
    if any(t.edge_tick(range(b[2], b[3])) for b in blocks):
        raise Refusal("the gdoc", "md2gdoc cannot rewrite a block that holds " + EDGE_TICK, why)
    if any(b[1] > nb or b[3] > na for b in blocks) and _after_footer(export, doc.get("documentId")):
        raise Refusal("the footer", "the gdoc holds words after its footer, a line appended there, which a rewrite of "
                                    "the footer would leave after it while the md holds them above it", why)
    for b in blocks:  # why its changes are not written in place: the plan's own first reason, `why`, where one block
        # holds them all, as the whole replace said it before PD-006; else the block's first change's
        cause = why if len(blocks) == 1 else next((failed[c] for c in every if c in failed and b[0] <= c[0] and
                                                   c[1] <= b[1] and b[2] <= c[2] and c[3] <= b[3]), why)
        try:
            _rewrite_block(plan, t, b, nb, na, cause)
        except Whole as w:  # what no request writes in a block either (a link's target of a kind never measured):
            # the block refused by its name, the footer's alone where it is the footer's
            name, footer = _block_label(t, b, nb, na)
            raise Refusal(name, w.what, cause, footer) from None
    _span_colors(doc, plan)
    _greens_mended(doc, plan)
    reqs = plan.requests()
    if plan.wordless():
        raise Refusal(plan.blocks[0]["name"] if plan.blocks else "the gdoc", "it would hold a unit with no words, or "
                      "a line of none at its edge, which the gdoc would not show", why)
    if _code_mark_sent(reqs):  # never sent, whatever `BLOCK_GUARD` says (`NEW_CODE_BLOCK`)
        raise Refusal(plan.blocks[0]["name"] if plan.blocks else "the gdoc", NEW_CODE_BLOCK, why)
    for n, shape in enumerate(request_shapes(doc, reqs)):
        if proven(shape):
            continue
        owner = next((b for b in plan.blocks + plan.kept_code if any(r is reqs[n] for r in b["requests"])), None)
        if owner is not None and not BLOCK_GUARD:  # a live measurement's batch, never a user's run (`BLOCK_GUARD`)
            continue
        said = _shape_said(shape)
        if owner is None:
            raise Refusal("the changes written in place beside it", "in one batch with the rewrite, a request of "
                          "theirs is one md2gdoc has not yet seen Google apply in that place", why, detail=said)
        raise Refusal(owner["name"], "its rewrite needs a request md2gdoc has not yet seen Google apply in that place",
                      owner["cause"], owner["footer"], detail=said)
    try:
        formatting_kept(doc, plan, reqs)
    except Whole as w:
        raise Refusal(plan.blocks[0]["name"] if plan.blocks else "the gdoc", "the write would lose formatting set in "
                      f"the gdoc, which no request is proven to put back there ({w.what})", why) from None
    return plan


def _block_comments(d, doc_id: str, blocks: list[dict]) -> list[dict]:
    """The open comments anchored in a block the batch rewrites (`anchored_comments`), which `carry_comments` writes
    again at their words once the block is written, as `write_doc()` carries every comment over a whole replace."""
    resp = d.get_doc(doc_id, comments=True)
    anchors = resp["tabs"][0]["documentTab"].get("commentAnchors", {})
    inside = set()
    for c in resp.get("comments", []):
        r = ((anchors.get(c.get("anchorId", "")) or {}).get("ranges") or [None])[0]
        if r and any(lo <= r["startIndex"] < max(hi, lo + 1) for b in blocks for lo, hi in b.get("cut", [b["range"]])):
            inside.add(c["commentId"])
    return [c for c in anchored_comments(resp) if c["id"] in inside]


def hole_of(w: Whole) -> dict:
    """`--json`'s `hole`: the name of the hole of the design a cause is (W2 to W11, `HOLE`), which its words no longer
    say (PT-087), so that an agent or a bug report can tell two apart; none for another cause."""
    return {"hole": w.key} if WHOLE.get(w.key) == HOLE else {}


def plain_cause(w: Whole) -> str:
    """Why a change is not written in place, in words a person reads: WHOLE's, but a request's shape, which `--json`
    gives (`shape`), left out."""
    if w.key == "model" and (" paragraph, " in w.what and "between" in w.what or "TableRow" in w.what):
        return "md2gdoc has not yet seen Google apply the request it would need there"
    return str(w)


def _left_said(left: list[Path]) -> str:
    """The words for files a refusal could not put back (`_put_back`): written by this run, changed since."""
    names = ", ".join(str(p) for p in left)
    return (f"nothing was written to the gdoc; {names} {'was' if len(left) == 1 else 'were'} written by this run "
            f"with the gdoc's change and changed since, so left as {'it stands' if len(left) == 1 else 'they stand'}")


def _refused_block(args, out: dict, md: Path, verb: str, r: Refusal, doc_text: str, after: str,
                   left: list | None = None, held: str = "", **fields) -> int:
    """PD-006's refusal: exit 3, nothing written, the state as it was. In words a person reads: that md2gdoc cannot
    yet write the change without risking the gdoc's other content, the block named by its first words and why it is
    not rewritten, the one way out, a run given --replace (`_replace_b`), with what that drops of the Doc's
    (`_white_lost`, of the Doc's body `doc_text` against the file's `after`), and, last, why the change is not
    written in place (`plain_cause`), which tests/roundtrip/misses.py groups by. `--json` adds the request's shape."""
    if left:
        fields["written"] = True
    said = (_left_said(left)[0].upper() + _left_said(left)[1:]) if left else "Nothing was written"
    return _finish(args, out, EXIT_MOVED, "refused_block", pushed=False, block=r.block, why=r.reason,
                   cause=str(r.cause), **hole_of(r.cause), **({"shape": r.detail} if r.detail else {}), **fields,
                   errors=[
                       f"{verb} refused: md2gdoc {BLOCK_REFUSED}. The block it is in, {r.block}, could not be "
                       f"rewritten either: {r.reason}. {said} and {state_path(md).name} is as it was; "
                       f"`md2gdoc {verb} --replace {md}` writes the whole md to the gdoc instead, its comments "
                       f"put back{_white_lost(doc_text, after)}. Not in place: {plain_cause(r.cause)}" +
                       (f".{held}" if held else "")])


def _instead_said(md: Path, r: Refusal, doc_text: str, after: str, done: bool) -> tuple[dict, str]:
    """What a whole replace made instead of PD-006's refusal says (`replace_instead`): `--json`'s `refusal`, the
    refusal it stands for, and the line that says which change, why edits cannot write it, that the gdoc is replaced
    whole because `avoid_whole_replace` is false, and how to turn that off."""
    fields = {"block": r.block, "why": r.reason, "cause": str(r.cause), **hole_of(r.cause),
              **({"shape": r.detail} if r.detail else {})}
    return fields, (
        f"md2gdoc cannot yet write this change to the gdoc by edits without risking the gdoc's other content. The "
        f"block it is in, {r.block}, "
        f"could not be rewritten either: {r.reason}. Not in place: {plain_cause(r.cause)}. So the whole gdoc "
        f"{'was' if done else 'would be'} replaced by the md, its comments put back"
        f"{_white_lost(doc_text, after)}, since avoid_whole_replace is false; to refuse such a change instead, set "
        f"`avoid_whole_replace: true` in {CONFIG_FILE}, or `\"avoid_whole_replace\": true` in "
        f"{state_path(md).name} for this file alone")


def _would_replace(md: Path, how: dict, doc_text: str, after: str) -> tuple[dict, list[str]]:
    """A dry run's `how` (`preview_b`) and the line it says: where PD-006's refusal stands and `replace_instead`
    let it through, the whole replace the run would make in its place, as `_instead_said` says it."""
    if how.get("write") != "refused":
        return how, []
    refusal, line = _instead_said(md, how["refusal"], doc_text, after, False)
    return {"write": "replace", "why": str(Whole("option")), "refusal": refusal}, [line]


def preview_b(args, state: dict, export: str, doc: dict | None, before: str, after: str, footer) -> dict:
    """What `push_b` would do, for a dry run: the same plan, nothing sent. Empty where nothing is written."""
    doc_id = state["doc_id"]
    doc_footer = split_footer(export, doc_id)[1]
    try:
        plan, kept = _planned(args, state, export, doc, before, after, doc_footer,
                              footer_on(_footer_link_as_doc(footer, doc_footer, state.get("link")), doc_footer,
                                        gdoc_level(doc_footer)))
    except Whole as w:
        return {"write": "replace", "why": str(w), "key": w.key}
    except Refusal as r:  # popped by the caller, which refuses as the push would (`_refused_block`)
        return {"write": "refused", "refusal": r}
    said = {"footer_kept": kept} if kept else {}
    if plan is None:
        return said
    return {"write": "block" if plan.blocks else "edits", "requests": len(plan.requests()), **said,
            **({"blocks": [b["name"] for b in plan.blocks]} if plan.blocks else {})}


def _footer_inside(export: str, doc_id: str) -> bool:
    """Whether the Doc holds its footer inside a code block: until 2026-12-15 `init` sent a file that ends in an open
    code block with nothing to close it, and Google's import took the footer in as lines of code."""
    at = _footer_at(export.rstrip("\n").split("\n"), doc_id)
    return at is not None and any(u["kind"][0] == "code" and u["map"][0] <= at[0] < u["map"][1]
                                  for u in units(export)[0])


def _emptied(doc: dict, export: str, before: _Apart | str, after: _Apart | str, cfg: dict) -> _Plan | None:
    """The plan where the file deleted everything above the footer and nothing of the footer but its time: one delete
    from the gdoc's start to the start of the footer's label, tables and the empty paragraphs between the units among
    it, so that the gdoc opens with the label, as Google's import of the file does. None where the change is another,
    or where no live run has proven the request (`proven`; `request_shapes` names it `to the footer`): the writer's
    other ways then, which leave empty paragraphs above the label or refuse."""
    t = _Texts(doc, export, before, after)
    if t.na or not t.nb or not len(t.B) - t.nb == len(t.A) == 4:
        return None
    try:
        E, D, _, _ = t.placed()
        if not _ends_in_footer(E) or D[-4]["paras"][0]["cell"] is not None:
            return None
        changes = {c for c in _changes_of(t) if c[0] >= t.nb}
        plan = plan_b(doc, export, before, after, cfg, only=changes, texts=t) or _Plan(E, doc)
        start, label = _body_paras(doc)[0]["start"], D[-4]["paras"][0]["start"]
        plan.edits.update(dict.fromkeys(range(len(E) - 4)))
        plan.add(start, [{"deleteContentRange": {"range": {"startIndex": start, "endIndex": label}}}])
        checked(doc, plan)
    except Whole:
        return None
    return plan


def label_plan(doc_id: str, export: str, doc: dict | None, level: int) -> "_Plan | None":
    """The requests that make a gdoc's old paragraph label the heading of `level` (PT-059), the gdoc's body and the
    footer's words, time and link left as they are: the push of the label alone, each shape proven (`plan_b`). None
    where the gdoc holds no old label, where `level` is 0, or where no proven requests write it, such as right after a
    code block: the old label then stays, as at a later push (`_planned`), and there it stays (`_code_last`)."""
    body, doc_footer = split_footer(export, doc_id)
    if doc is None or doc_footer is None or getattr(doc_footer, "level", FOOTER_LEVEL) or not level or \
            _code_last(body):
        return None
    try:
        plan = plan_b(doc, export, _Apart(body, doc_footer), _Apart(body, Footer(doc_footer, level)), {})
        if plan is not None:
            checked(doc, plan)
    except Whole:
        return None
    return plan


def _code_last(body: str) -> bool:
    """Whether a body ends in a code block, where the gdoc's footer label keeps the level it has (PT-059): right under
    the block's closing mark a heading label stops the delete of the block (`a code block deleted with a code block
    or a heading right after it`, CB-030 F22 on the model), which the old label lets through."""
    us = units(body)[0]
    return bool(us) and us[-1]["kind"][0] == "code"


def _label_written(args, out: dict, d, doc_id: str, export: str, doc: dict | None, level: int, then: str) -> str:
    """After a whole replace, which sends the old label (`sent_label`): the label made the heading of `level` by
    `label_plan`'s requests, the gdoc then read again; the export it leaves. A batch Google refuses leaves the old
    label, which the next push writes again: said among the run's warnings, and in `--json`'s `label_refused`, its
    status, Google's words and the first request, so a live run names the refusal; so does any other error of Google's
    or of the network there, a 429 or a 5xx, never one that stops the command before its state is saved."""
    plan = label_plan(doc_id, export, doc, level)
    if plan is None:
        return export
    reqs = plan.requests()
    try:
        d.batch_update(doc_id, reqs, doc.get("revisionId"))
    except Exception as e:
        status = getattr(getattr(e, "resp", None), "status", None) or getattr(e, "status", None)
        # any answer of Google's, a 429 or a 5xx too, or the network failing: the label is the footer's look alone, and
        # `init` or the whole replace has written the gdoc and the md, so the state is saved and the next write for an
        # edit tries the label again
        if status is not None or isinstance(e, OSError) or type(e).__name__ in ("HttpError", "TransportError"):
            out["label_refused"] = {"status": status, "message": str(e)[:200], "first": json.dumps(reqs[0])[:200]}
            out["warnings"] = [*out.get("warnings", []), (
                f"the gdoc's footer label is left the old one: Google did not take the requests that make it the "
                f"heading ({str(e)[:200]}); the first was {json.dumps(reqs[0])[:200]}; the next write for an edit "
                f"tries again")]
            return export
        raise
    return read_doc(args, out, d, doc_id, None, then)[1]


def _planned(args, state: dict, export: str, doc: dict | None, before: str, after: str, doc_footer,
             footer, as_is: bool = False) -> tuple[_Plan | None, str]:
    """The plan of a push, and what it says of a footer it leaves as the Doc has it: the footer added or taken away
    (`footer` against `doc_footer`) is a block of its own (PD-006), and where its rewrite is refused the rest of the
    change is planned with the Doc's footer as it is, so that the refusal of one block that the file's own text
    does not hold never stops every later push. `before` and `after` are the two bodies, each read apart from its
    footer (`_read_apart`); but where the Doc holds its footer inside a code block (`_footer_inside`) both are read
    so."""
    if getattr(args, "replace", False):
        raise Whole("replace")
    if footer is not None and doc_footer is not None and _code_last(after) and \
            getattr(footer, "level", FOOTER_LEVEL) != getattr(doc_footer, "level", FOOTER_LEVEL):
        footer = Footer(footer, getattr(doc_footer, "level", FOOTER_LEVEL))  # the gdoc's label kept (`_code_last`)
    join = with_footer if _footer_inside(export, state["doc_id"]) else _Apart
    old_full, new_full = join(before, doc_footer), join(after, footer)
    a, b = _read_apart(old_full), _read_apart(new_full)
    if [reading(u) for u in a] == [reading(u) for u in b] and held(a) == held(b):
        return None, ""  # a change no Doc shows: the file's own form (`held`)
    if doc is None:
        raise SystemExit(f"md2gdoc: {NO_DOCS_API}; a file synced md2gdoc 0.2.0's way edits the gdoc through the Docs "
                         f"API; enable it (docs/setup.md, step 2)")
    cfg = settings(args, state)
    if cfg.get("tick") == "replace":  # not built since PD-006 (`TICK_REPLACE`): said once a run, the literal written
        if "tick: replace" not in _WARNED:
            _WARNED.add("tick: replace")
            print(f"md2gdoc: tick: replace {TICK_REPLACE}", file=sys.stderr)
        cfg = {**cfg, "tick": "literal"}
    try:
        if (doc_footer is None) != (footer is None):
            raise Whole("W2", "the footer created or removed")
        plan = _emptied(doc, export, old_full, new_full, cfg) if doc_footer and footer and not after.strip() else None
        plan = plan or plan_b(doc, export, old_full, new_full, cfg)
        if plan is not None:
            checked(doc, plan)
        return plan, ""
    except Whole as w:  # PD-006: the block rewrite, else a refusal (`Refusal`)
        if doc_footer is not None and footer is not None and not as_is and \
                getattr(footer, "level", FOOTER_LEVEL) != getattr(doc_footer, "level", FOOTER_LEVEL):
            # PT-059's safety net: the label's new level goes only with a change written in place whole. Where any of
            # it is not, such as the label right after a code block, where no request is proven for it, the plan is
            # made again with the gdoc's own label, as before PT-059: its time line and the rest of the change
            # written as they were, never a refusal, a whole replace or another block rewrite for the label
            return _planned(args, state, export, doc, before, after, doc_footer,
                            Footer(footer, getattr(doc_footer, "level", FOOTER_LEVEL)), as_is=True)
        try:
            return plan_blocks(doc, export, old_full, new_full, cfg, w,
                               (doc_footer is not None, footer is not None)), ""
        except Refusal as r:
            if not r.footer or (doc_footer is None) == (footer is None):
                raise
            plan, _ = _planned(args, state, export, doc, before, after, doc_footer, doc_footer, as_is=True)
            return plan, (f"the gdoc's footer is left as it is, {'with no footer' if doc_footer is None else 'not '
                          'taken away'}: md2gdoc cannot yet {'add' if doc_footer is None else 'take away'} the "
                          f"footer without risking the gdoc's other content ({r.reason}); every later push tries "
                          f"again")


def _insert_parts(what: str) -> tuple[str, frozenset]:
    """An insert's shape text (`_insert_text`) as its newlines and words, and the classes of character it names."""
    text, _, classes = what.partition(" ")
    return text, frozenset(classes.split(",")) if classes else frozenset()


# PD-006, the session's choice, still provisional: an insert's character classes are proven apart from its place.
# Plan step 5's live run did not test it apart: each insert it sent was measured in its own place. An insert's shape
# is proven where SHAPES holds it, or where SHAPES holds its place (the
# shape with no class named: kind, newlines and words, where in the paragraph, what stands beside it) and each class
# it names in an insert into a paragraph of the same kind, wherever there; a proven insert of letters in a code line
# proves letters in any code line. Held out of the split, each still proven only in its own place: a tab, which
# first in a paragraph is a nesting level to `createParagraphBullets` (the live run's W3), and a line break, U+000B,
# which is a break of the paragraph's lines to the export (W8); a control character is in no recorded insert at all.
# The evidence for a place or a class comes only from inserts that hold none of them (gate round 1, finding 3: the
# place of `\nw+\n\nw+` at a paragraph's end was in SHAPES only by an insert that held a tab).
PLACED_CLASSES = frozenset({"tab", "line break", "control"})


def proven_strictly(shape: tuple) -> bool:
    """Whether a request shape is proven, the proof rule in force (PD-005 R6, PROOF_RULE "strict"): in SHAPES, or an
    insert proven by its place and its classes apart. Never `createParagraphBullets` over a paragraph that is an
    item still: Google changes every item that shares its list's id, which its import gives every `-` list parted
    only by paragraphs (the live run's E2 `numbered`, both runs: nine items of three lists numbered, the request's
    range two of the lists); a recipe takes the bullet off first."""
    if shape[0] == "createParagraphBullets" and shape[2] in ITEM_KINDS:
        return False
    if shape in SHAPES:
        return True
    if shape[0] != "insertText":
        return False
    text, classes = _insert_parts(shape[1])
    return not classes & PLACED_CLASSES and (shape[0], text) + shape[2:] in INSERT_PLACES and \
        all((shape[2], c) in INSERT_CLASSES for c in classes)


# PD-006's looser rule of 2026-12-15, rejected 2026-12-17 and in force only where PROOF_RULE says "looser": a request
# is sent where a shape of SHAPES matches it in fields 1 to 3 and 7, its kind, what it carries, the kind of paragraph
# and what its range covers, whatever fields 4 to 6 say, its place in the paragraph and what stands on each side; the
# batch then passes the closing check and `_formatting_lost` as every batch does (`checked`). The exceptions, where
# place is part of what the request does: a range's extent (field 4: `part`, `text`, `paras`) matches only the same;
# a `createParagraphBullets` beside a list item, an insert of a class of PLACED_CLASSES and a table's row are sent only
# in a shape of their own proven; a `createParagraphBullets` over an item never. A shape Google was seen to refuse or
# to do otherwise (SEEN_OTHERWISE), and every shape that matches one of them in the fields the rule reads, stays
# refused. A state no field names, which item of a box split keeps the tick or the look a new row takes, has its own
# guard in the writer, whatever rule sends the request (`_new_units`, `_row_takes`, `_fill`).
ITEM_KINDS = ("bullet", "ordered", "box")  # the kinds of a paragraph that is a list item (`_skeleton`)
ROW_REQUESTS = ("insertTableRow", "deleteTableRow")
# The shapes Google refused or wrote otherwise than the model of a gdoc (tests/test_docmodel.py): of the record and
# the live run, those Google refused alone and those the model gives otherwise; and of the live run's stages 4 on,
# those `stage_rule` keeps out as refused, differs from the model, left wrong, or not the model's gdoc before it was
# fixed for the answer. tests/test_docmodel.py holds this set equal to that evidence and writes it again with
# `python3 tests/test_docmodel.py seen`.
SEEN_OTHERWISE = frozenset({
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'ordered', 'paras', 'empty', 'empty', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'paras', 'empty', 'bullet', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'paras', 'empty', 'empty', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'paras', 'empty', 'para', ''),
    ('createParagraphBullets', 'BULLET_DISC_CIRCLE_SQUARE', 'para', 'paras', 'para', 'empty', ''),
    ('createParagraphBullets', 'NUMBERED_DECIMAL_ALPHA_ROMAN', 'bullet', 'paras', 'bullet', 'bullet', ''),
    ('createParagraphBullets', 'NUMBERED_DECIMAL_ALPHA_ROMAN', 'bullet', 'paras', 'empty', 'empty', ''),
    ('deleteContentRange', '', 'cell', 'paras', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'cell', 'paras', 'edge', 'edge', 'styled'),
    ('deleteContentRange', '', 'cell', 'paras', 'plain', 'edge', 'edge'),
    ('deleteContentRange', '', 'code', 'paras', 'edge', 'edge', 'mark'),
    ('deleteContentRange', '', 'code', 'paras', 'edge', 'mark', 'mark'),
    ('deleteContentRange', '', 'code', 'paras', 'edge', 'styled', 'mark'),
    ('deleteContentRange', '', 'code', 'paras', 'styled', 'mark', 'edge'),
    ('deleteContentRange', '', 'heading', 'paras', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'para', 'paras', 'edge', 'edge', 'link'),
    ('deleteContentRange', '', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('deleteContentRange', '', 'para', 'paras', 'edge', 'mark', 'plain'),
    ('deleteContentRange', '', 'para', 'paras', 'plain', 'edge', 'edge'),
    ('deleteContentRange', '', 'quote', 'text', 'edge', 'edge', 'plain'),
    ('deleteParagraphBullets', '', 'code', 'paras', 'empty', 'para', ''),
    ('deleteParagraphBullets', '', 'empty', 'paras', 'para', 'edge', ''),
    ('deleteParagraphBullets', '', 'heading', 'text', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'para', 'paras', 'edge', 'edge', ''),
    ('deleteParagraphBullets', '', 'quote', 'text', 'empty', 'empty', ''),
    ('insertTableRow', 'below', 'body row', '', '', 'body row', 'foregroundColor,italic,styled,weightedFontFamily'),
    ('insertTableRow', 'below', 'header row', '', '', 'edge', 'bold,styled,tableHeader'),
    ('insertText', '', 'outside', '', '', '', ''),
    ('insertText', '\n\nw+ astral,control,format,symbol', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw+ control', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw+ tab', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w', 'code', 'start', 'edge', 'mark', ''),
    ('insertText', 'w', 'quote', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\n\nw+ control', 'para', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\n\nw+', 'bullet', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw+ control', 'code', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw+ tab', 'bullet', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw\n', 'box', 'start', 'edge', 'plain', ''),
    ('pinTableHeaderRows', '', 'outside', '', '', '', ''),
    ('updateParagraphStyle', 'fields alignment', 'para', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'code', 'paras', 'empty', 'para', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'empty', 'paras', 'para', 'edge', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'heading', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'para', 'paras', 'edge', 'edge', ''),
    ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,'
     'spaceBelow,spacingMode', 'quote', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'fields alignment,lineSpacing', 'para', 'paras', 'edge', 'edge', ''),
    ('updateParagraphStyle', 'fields indentEnd,indentFirstLine,indentStart', 'para', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'fields indentEnd,indentFirstLine,indentStart', 'quote', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'fields indentFirstLine,indentStart,spaceAbove,'
     'spaceBelow', 'para', 'text', 'bullet', 'bullet', ''),
    ('updateParagraphStyle', 'fields lineSpacing', 'para', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'fields spacingMode', 'bullet', 'text', 'empty', 'para', ''),
    ('updateParagraphStyle', 'fields spacingMode', 'bullet', 'text', 'para', 'empty', ''),
    ('updateParagraphStyle', 'fields spacingMode', 'bullet', 'text', 'para', 'para', ''),
    ('updateParagraphStyle', 'heading', 'bullet', 'text', 'bullet', 'bullet', ''),
    ('updateParagraphStyle', 'normal', 'code', 'text', 'code', 'para', ''),
    ('updateParagraphStyle', 'normal', 'code', 'text', 'empty', 'code', ''),
    ('updateParagraphStyle', 'normal', 'empty', 'text', 'para', 'para', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'edge', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'empty', 'para', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'para', 'edge', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'para', 'para', ''),
    ('updateParagraphStyle', 'normal', 'quote', 'text', 'empty', 'empty', ''),
    ('updateTextStyle', 'backgroundColor on', 'bullet', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'backgroundColor on', 'para', 'part', 'plain', 'plain', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'bullet', 'paras', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'empty', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,'
     'underline off', 'quote', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'bullet', 'paras', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'bold off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'quote', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'fontSize on', 'para', 'part', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'fontSize,foregroundColor,weightedFontFamily on', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'bullet', 'paras', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'italic off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'heading', 'text', 'edge', 'edge', 'styled'),
    ('updateTextStyle', 'italic off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'quote', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'bullet', 'paras', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'link off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'quote', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link on', 'cell', 'part', 'link', 'edge', 'link'),
    ('updateTextStyle', 'link on', 'cell', 'part', 'link', 'link', 'link'),
    ('updateTextStyle', 'link on', 'cell', 'part', 'plain', 'link', 'link'),
    ('updateTextStyle', 'link on', 'para', 'part', 'plain', 'link', 'link'),
    ('updateTextStyle', 'strikethrough off', 'bullet', 'paras', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'quote', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'bullet', 'paras', 'edge', 'plain', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'quote', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'link', 'link', 'link'),
    ('updateTextStyle', 'weightedFontFamily on', 'code', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'code', 'text', 'edge', 'edge', 'plain'),
})


def rule_key(shape: tuple) -> tuple:
    """The fields the looser rule matches a shape by: 1 to 3 and 7, and for a request other than an insert or a row its
    extent, field 4; of an insert's field 2 its newlines and words alone (`_insert_parts`): an insert holding every
    class of character one seen otherwise held is like it, whatever more it holds (`refused_by_rule`)."""
    if shape[0] == "insertText":
        return (shape[0], _insert_parts(shape[1])[0], shape[2], shape[6])
    return (*shape[:3], shape[6]) if shape[0] in ROW_REQUESTS else (*shape[:4], shape[6])


def refused_by_rule(shape: tuple, lenient: bool = False, seen: frozenset | None = None,
                    seen_keys: frozenset | None = None) -> str:
    """Why PD-006's looser rule (PROOF_RULE "looser", rejected 2026-12-17) refuses a request shape, by its clause; ""
    where it is sent; the real-edit replay's mode `rule` and the hold-out test run it. With `lenient`, the other
    reading of two clauses PD-006 leaves open, kept for the real-edit replay alone (tests/roundtrip/replay.py, mode
    `lenient`): a table's row matched like any request, and only the very shapes of `seen` refused. `seen` is
    SEEN_OTHERWISE unless given, with `seen_keys` its shapes by `rule_key`."""
    if seen is None:
        seen, seen_keys = SEEN_OTHERWISE, _SEEN_KEYS
    elif seen_keys is None:
        seen_keys = frozenset(rule_key(k) for k in seen)
    if proven_strictly(shape):
        return ""
    name = shape[0]
    if name == "createParagraphBullets" and shape[2] in ITEM_KINDS:
        return "bullets over a list item"
    if name == "createParagraphBullets" and (shape[4] in ITEM_KINDS or shape[5] in ITEM_KINDS):
        return "bullets beside a list item, not in a proven place"
    if name in ROW_REQUESTS and not lenient:
        return "a table's row, not in a proven place"
    if name == "insertText" and shape[2] == "box":  # which pieces of a box split keep its tick goes by the insert's
        # place, at the start or after it (the fourth live run's H1), so lenient or not, an insert in a box is sent only
        # in a place proven
        return "an insert in a box, not in a proven place"
    if shape in seen:
        return "seen refused or done otherwise"
    if not lenient and rule_key(shape) in seen_keys and (name != "insertText" or any(
            k[0] == name and rule_key(k) == rule_key(shape) and _insert_parts(k[1])[1] <= _insert_parts(shape[1])[1]
            for k in seen)):  # an insert like a seen one: its newlines and words, and every class of character the
        # seen one held, whatever more it holds (so one of a tab or a control character blocks no plain insert)
        return "like a shape seen refused or done otherwise"
    if name != "insertText":
        if rule_key(shape) in _RULE_OTHERS:
            return ""
        return "proven with another extent alone" if (*shape[:3], shape[6]) in _RULE_KINDS else \
            "not proven in any place"
    text, classes = _insert_parts(shape[1])
    if classes & PLACED_CLASSES:
        return "a tab, a line break or a control character, not in a proven place"
    if (text, shape[2], shape[6]) not in _RULE_INSERTS:
        return "its newlines and words not proven in that kind of paragraph"
    if not all((shape[2], c) in INSERT_CLASSES for c in classes):
        return "a class of character not proven in that kind of paragraph"
    return ""


_SEEN_KEYS = frozenset(rule_key(k) for k in SEEN_OTHERWISE)


def use_shapes(shapes) -> None:
    """SHAPES made `shapes`, and every set the two rules read off it with it: an insert's place and its classes of
    character proven apart (INSERT_PLACES, INSERT_CLASSES; an insert of a class of PLACED_CLASSES proves neither),
    and the looser rule's keys; once at import, and for a replay with fewer shapes (PT-066 step 3's leave-one-out)."""
    global SHAPES, _SPLIT_INSERTS, INSERT_PLACES, INSERT_CLASSES, _RULE_INSERTS, _RULE_OTHERS, _RULE_KINDS
    SHAPES = frozenset(shapes)
    _SPLIT_INSERTS = [k for k in SHAPES if k[0] == "insertText" and not _insert_parts(k[1])[1] & PLACED_CLASSES]
    INSERT_PLACES = frozenset((k[0], _insert_parts(k[1])[0]) + k[2:] for k in _SPLIT_INSERTS)
    INSERT_CLASSES = frozenset((k[2], c) for k in _SPLIT_INSERTS for c in _insert_parts(k[1])[1])
    _RULE_INSERTS = frozenset((_insert_parts(k[1])[0], k[2], k[6]) for k in _SPLIT_INSERTS)
    _RULE_OTHERS = frozenset(rule_key(k) for k in SHAPES if k[0] != "insertText")
    _RULE_KINDS = frozenset((*k[:3], k[6]) for k in SHAPES)


use_shapes(SHAPES)  # the inserts proven by place and by class (INSERT_PLACES, INSERT_CLASSES), the looser rule's sets


# The proof rule in force, one word to switch: "strict", a shape of SHAPES or an insert proven by its place and its
# classes apart (`proven_strictly`), or "looser", PD-006's rule of 2026-12-15 (`refused_by_rule`). The looser rule was
# rejected 2026-12-17 by the bar set before its test (PD-006; chadkit/work/PT-066/holdout.py): left one file out, of
# 342 whole commits it wrote 204 clean and lost formatting in 2 against strict's 171 and 1, of 704 edits 527 and 4
# against 484 and 2
PROOF_RULE = "strict"


def proven(shape: tuple) -> bool:
    """Whether the proof rule in force sends a request shape: SHAPES, or an insert proven by its place and classes
    apart (`proven_strictly`); with PROOF_RULE "looser", PD-006's rejected rule (`refused_by_rule`)."""
    return proven_strictly(shape) if PROOF_RULE == "strict" else not refused_by_rule(shape)


def _code_mark_sent(requests: list[dict]) -> bool:
    """Whether a batch puts in the code mark U+E907, which Google drops from an insert (`NEW_CODE_BLOCK`)."""
    return any(CODE_MARK in r.get("insertText", {}).get("text", "") for r in requests)


def _shape_said(shape: tuple) -> str:
    name, what, kind, where, before, after, over = shape
    said = f"{name} {what} on a {kind} paragraph, {where}, between {before} and {after}" if not name.endswith("Row") \
        else f"{name} {what} on a {kind}{' that holds ' * bool(over)}{over}, above {after}"
    return said.replace("  ", " ").replace("\n", "\\n")


def unproven(doc: dict, requests: list[dict]) -> None:
    """Raises Whole("model") for a batch holding a request whose shape no recorded case proves (`proven`), or one
    that puts in the code mark U+E907 (`_code_mark_sent`)."""
    if _code_mark_sent(requests):
        raise Whole("model", "the code mark U+E907 put in, which Google drops from an insert (the live run's B1)")
    for shape in request_shapes(doc, requests):
        if proven(shape):
            continue
        name, what, kind, where, before, after, over = shape
        if name == "updateTextStyle" and what == "link on" and "link" in (before, after, over):
            raise Whole("model", "a link put on or changed beside another link: Google gave the other words the new "
                                 "address")  # LK-001 raw D27
        raise Whole("model", _shape_said(shape))


def push_b(args, out: dict, md: Path, state: dict, d, export: str, doc: dict | None, before: str, after: str,
           footer, verb: str, quiet: str, undo=None) -> int:
    """The file's change from `before`, the file's body the Doc now shows, to `after` written to the Doc on a state of
    rules 2 by R6's writer (PD-005): the requests `plan_b` gives, and since PD-006 the block rewrites `plan_blocks`
    gives where it raises Whole, in one batch carrying the settled read's revision, the comments of a rewritten block
    carried after it; PD-006's refusal where a block is not rewritten (`_refused_block`); the whole replace
    (`_replace_b`) for a run given --replace, or in place of that refusal (`replace_instead`). Then the closing
    check: the Doc read again
    by the settled read, and its reading must be, unit for unit, the Doc's before with the written units the file's;
    else exit 3, the state as it was, the unit named. A batch Google refuses as planned on an older revision raises
    Stale, which the command answers by beginning again (R1, the retry rule); one refused for anything else is exit 3
    naming its first request, the file put back by `undo` (`_put_back`) where a sync wrote it first. The state then
    holds `after` and the read after the write, unless another writer wrote between (R2)."""
    doc_id = state["doc_id"]
    doc_footer = split_footer(export, doc_id)[1]
    try:
        plan, kept = _planned(args, state, export, doc, before, after, doc_footer,
                              footer_on(_footer_link_as_doc(footer, doc_footer, state.get("link")), doc_footer,
                                        gdoc_level(doc_footer)))
    except Whole as w:  # --replace (PD-006); `replace_instead`'s is the Refusal below
        if w.key != "replace":  # never a whole replace the person did not ask for
            raise RuntimeError(f"a whole replace not asked for: {w}") from w
        return _replace_b(args, out, md, state, d, export, after, footer, w, verb)
    except Refusal as r:  # on a later attempt of the retry rule, after an earlier one wrote the file: put back
        if replace_instead(args, state, md):  # `avoid_whole_replace: false`: the whole replace, said
            refusal, line = _instead_said(md, r, split_footer(export, doc_id)[0], after, True)
            return _replace_b(args, out, md, state, d, export, after, footer, Whole("option"), verb, said=line,
                              refusal=refusal)
        return _refused_block(args, out, md, verb[:-2], r, split_footer(export, doc_id)[0], after,
                              left=undo() if undo is not None else None, held=held_back(args, state, md))
    if kept:
        announce(args, out, kept)
    if plan is None:
        state.update(version=d.version(doc_id), snapshot=split_footer(export, doc_id)[0], local=after)
        state.pop(PENDING, None)
        save_state(md, state)
        return _finish(args, out, EXIT_OK, "nothing_to_push" if verb == "pushed" else verb, pushed=False,
                       version=state["version"], lines=[quiet])
    reqs = plan.requests()
    if plan.passed != reqs:  # no path of the writer goes round `checked`
        raise RuntimeError("a batch planned that did not pass the check of what it would lose")
    comments = _block_comments(d, doc_id, plan.blocks) if plan.blocks else []
    try:
        reply = d.batch_update(doc_id, reqs, doc.get("revisionId"))
    except Exception as e:
        status = getattr(getattr(e, "resp", None), "status", None) or getattr(e, "status", None)
        if stale_revision(status, str(e)):
            raise Stale() from e
        if status == 400:  # Google applies a batch whole or not at all: nothing of it is in the Doc; and the file,
            # where a sync wrote it before the batch (`undo`), is put back, so neither side is written and the next
            # run, with nothing changed, plans the same batch and is refused the same way, never in a loop here
            left = undo() if undo is not None else []
            out["written"] = bool(left)
            return _finish(args, out, EXIT_MOVED, "refused_requests", pushed=False, errors=[
                f"{verb[:-2]} refused: Google refused the requests ({str(e)[:200]}); the first was "
                f"{json.dumps(reqs[0])[:200]}; " + (_left_said(left) if left else "nothing was written") +
                f", {state_path(md).name} is as it was"])
        raise
    made = ((reply or {}).get("writeControl") or {}).get("requiredRevisionId") if isinstance(reply, dict) else None
    _, new_export, after_doc = read_doc(args, out, d, doc_id, None, (
        f"the Doc was written and {state_path(md).name} was not, so the next sync reads both sides as changed and "
        f"merges them; run sync"))
    # The comments anchored in a rewritten block, carried after the read, so that its revision is the batch's own
    moved = carry_comments(d, doc_id, comments) if comments else {}
    how = f"{len(reqs)} requests" + "".join(f", a block rewrite of {b['name']}" for b in plan.blocks) + _carried(moved)
    write = "block" if plan.blocks else "edits"
    if made and after_doc is not None and after_doc.get("revisionId") != made:
        return _finish(args, out, EXIT_OK, verb, pushed=True, state_moved=False, write=write, requests=len(reqs),
                       **moved, lines=[f"{verb} {state['link']} by {how}"], errors=[*_uncarried(moved),
                           f"the Doc changed again right after this write, by another writer: "
                           f"{state_path(md).name} keeps the last sync's texts, so the next sync merges that change"])
    # Every unit, written or not, at the level of `held`: its reading and what the Doc holds beyond it, white space
    # and all, since a batch can move or spoil a unit beside the one it writes and the export is read whole anyway
    read = read_literals(units(after)[0], units(new_export)[0])  # a block in its literal form read as the file's
    got = list(zip([reading(u) for u in read], held(read)))
    want = plan.expected()
    if got != want:
        k = next((k for k, (g, w) in enumerate(zip(got, want)) if g != w), min(len(got), len(want)))
        unit = (got[k] if k < len(got) else want[k])[0]
        words = "".join(t[0] for t in unit[1])[:60]
        what = f" ({_held_differs(got[k][1], want[k][1])})" if k < min(len(got), len(want)) and \
            got[k][0] == want[k][0] else ""
        return _finish(args, out, EXIT_MOVED, "check_failed", pushed=True, write=write, requests=len(reqs),
                       **moved, errors=[*_uncarried(moved), f"{verb[:-2]}: the Doc does not read as the file after "
                                        f"the write: unit {k + 1}, {unit[0][0]} {words!r}{what}; "
                                        f"{state_path(md).name} is as it was, so the next sync merges what the Doc "
                                        f"now holds"])
    state.update(version=d.version(doc_id), snapshot=split_footer(new_export, doc_id)[0], local=after)
    state.pop(PENDING, None)  # a new base: what a conflict left to resolve was resolved against the old one
    save_state(md, state)
    return _finish(args, out, EXIT_OK, verb, pushed=True, doc_id=doc_id, link=state["link"], version=state["version"],
                   write=write, requests=len(reqs), **moved, lines=[f"{verb} {state['link']} by {how}"],
                   errors=_uncarried(moved))


def announce(args, out: dict, line: str) -> None:
    """A line said before the write it is about: on stderr at once, or in `--json`'s warnings."""
    if args.json:
        out["warnings"] = [*out.get("warnings", []), line]
    else:
        print(line, file=sys.stderr, flush=True)


def _white_lost(doc_text: str, after: str) -> str:
    """The word on the tabs and non-breaking spaces a whole replace drops, in PD-006's refusal, which names the whole
    replace as its way out (`_refused_block`): those the Doc holds beyond the file's. The carry reads each as a
    space, so the file never held one a person typed in the Doc (PT-066 step 3, release B part 2a, the fifth repair,
    item 6; tests/test_writer.py KnownGapDocWhite). Counted unit by unit,
    each of the Doc's units against the file's at its place (`_in_order`), so that one the file holds in another unit
    hides none the Doc holds (the sixth repair, item 5); a unit the file has none at, its delete, drops none."""
    theirs, mine = units(doc_text)[0], units(after)[0]
    n = sum(max(0, "\n".join(u["src"]).count(ch) - "\n".join(mine[k]["src"]).count(ch))
            for j, k in _in_order(mine, theirs).items() for u in (theirs[j],) for ch in ("\t", "\xa0"))
    return f"; the Doc holds {n} tab or non-breaking space character{'s' if n > 1 else ''} more than the file, " \
           f"which it drops" if n else ""


def _replace_b(args, out: dict, md: Path, state: dict, d, export: str, after: str, footer, why: Whole,
               verb: str, said: str = "", **fields) -> int:
    """The whole replace of a state of rules 2 (PD-005, R6, "Every whole replace"), since PD-006 reached by a run
    given --replace alone, or in place of PD-006's refusal where `avoid_whole_replace` is false (`replace_instead`),
    which `said` then says among the run's errors, with `fields` (`refusal`); nothing is said before it is sent:
    the file as written sent by `files.update`, only while one more export equals the settled read; the comments
    carried over as `write_doc` carries them. Then the settled read is the snapshot; what Google's import made
    otherwise than the file is said."""
    doc_id = state["doc_id"]
    if not same_export(d.export(doc_id), export):
        return _finish(args, out, EXIT_MOVED, "refused_doc_changed", pushed=False, errors=[
            f"{verb[:-2]} refused: the Doc changed while writing; " +
            (f"{who(md, state)} was written by this run, {state_path(md).name} is as it was, so the next sync merges "
             f"both; " if out.get("written") else "") + "run it again"])
    comments = anchored_comments(d.get_doc(doc_id, comments=True))
    sent = to_send(after, footer)
    d.update(doc_id, sent)
    moved = carry_comments(d, doc_id, comments)
    then = (f"the Doc was written and {state_path(md).name} was not, so the next sync reads both sides as changed and "
            f"merges them; run sync")
    _, new_export, new_doc = read_doc(args, out, d, doc_id, None, then)
    imported = new_export
    if footer is not None and GDOC_LEVEL:  # the label, sent as the old paragraph, made the heading (PT-059)
        new_export = _label_written(args, out, d, doc_id, new_export, new_doc,
                                    footer_on(footer, split_footer(export, doc_id)[1], GDOC_LEVEL).level, then)
    state.update(version=d.version(doc_id), snapshot=split_footer(new_export, doc_id)[0], local=after)
    state.pop(PENDING, None)
    save_state(md, state)
    how = f"a whole replace ({why}){_carried(moved)}"
    errors = ([said] if said else []) + _uncarried(moved)
    if not _reads_as(imported, sent):
        lost = diff(sent, imported, f"{md} (sent)", f"{md} (Doc)")
        errors.append(f"the Doc reads otherwise than the file after Google's import; `pull --force` would write it "
                      f"back (docs/features.md lists what the converter loses):\n{lost}")
    return _finish(args, out, EXIT_OK, verb, pushed=True, doc_id=doc_id, link=state["link"], version=state["version"],
                   write="replace", why=str(why), **moved, **fields, lines=[f"{verb} {state['link']} by {how}"],
                   errors=errors)


# ---- The config file (PD-005, "The config file"; PLR-20261207-03): one `config.yaml` in the config directory for
# every synced file, every option listed with its default and each other value commented out under it. A per-file
# setting is a key of the file's state file. Precedence: a flag of this run, the environment, the state file, the
# config file, the built-in default. The script reads the small part of YAML the file needs itself (PD-002): a line
# is empty, a comment, `---` or `...`, or `key: value`, the value ending at ` #` and losing one pair of quotes.
# Anything else, an unknown key, and a value its key does not take, is a warning naming the line, never an exit.

CONFIG_FILE = "config.yaml"
OPTIONS = {  # name: (the values it takes, None for any of its kind; its default; what it is)
    "account": (None, "default", "the profile a run logs in with (--account, $MD2GDOC_ACCOUNT)"),
    "scope": (SCOPES, SCOPES[0], "the Drive scope a new profile asks for (--scope)"),
    "footer": (("true", "false"), "true", "the footer at the Doc's end (--no-footer at init)"),
    "edits_only": (("false", "true"), "false", "refuse a whole replace (--edits-only at init)"),
    "avoid_whole_replace": (("true", "false"), "true", "true refuses a change edits cannot write; false replaces the "
                            "whole gdoc then, and says so"),
    "tick": (("literal", "replace"), "literal", "a box ticked in the file: `[x] ` before the text, or a whole replace"),
    "read_gap": (None, "2", "seconds between the two exports of a read, 2 to 60"),
}
GAP_RANGE = (2.0, 60.0)  # R1 measured 2 seconds; more than a minute a try, five tries, is no read a person waits for
# Options PD-005's config table names that this release does not offer: each would change nothing, since the writer
# has no request for what it chooses between, so a line setting one is a warning and is not read.
# `tick: replace` asked the whole replace for a box's state, which since PD-006 a run given --replace makes: not
# built, so the literal form is written; the value stays in OPTIONS, whose text the live run's config file records
TICK_REPLACE = ("is not built (a whole replace is made by a run given --replace, or with avoid_whole_replace false "
                "in place of a refusal); the literal form is written")
NOT_BUILT = {
    "new_block": "a new code block, rule or quote is written in its literal form where one is measured, else "
                 "refused: no other way is built",
    "footnote": "no request of the writer writes a footnote: each is refused",
    "image": "no request of the writer writes an image: each is refused",
}


def config_text() -> str:
    """The config file as the tool writes it: every option with its default, each other value commented out."""
    out = ["# md2gdoc's settings for every synced file (PD-005). A file's own setting is a key of its FILE.gdoc.json;",
           "# a flag of a run comes first, then the environment, then the state file, then this file.", ""]
    for name, (values, default, what) in OPTIONS.items():
        out.append(f"# {what}")
        out.append(f"{name}: {default}")
        out += [f"# {name}: {v}" for v in values or () if v != default]
    return "\n".join(out) + "\n"


def read_config(text: str) -> tuple[dict, list[str]]:
    """The options a config file sets, and a warning for each line it cannot take."""
    got, warnings = {}, []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") or line in ("---", "..."):
            continue
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)[ \t]*:[ \t]*(.*)$", line)
        if not m:
            warnings.append(f"{CONFIG_FILE} line {n}: not `key: value`, so not read: {raw!r}")
            continue
        key, value = m.group(1), re.split(r"[ \t]#", m.group(2), maxsplit=1)[0].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key in NOT_BUILT:
            warnings.append(f"{CONFIG_FILE} line {n}: {key} is not built yet ({NOT_BUILT[key]}); not read")
            continue
        if key not in OPTIONS:
            warnings.append(f"{CONFIG_FILE} line {n}: no option {key!r}; the options are {', '.join(OPTIONS)}")
            continue
        if not option_ok(key, value):
            warnings.append(f"{CONFIG_FILE} line {n}: {key} takes {_takes(key)}, not {value!r}; the default "
                            f"{OPTIONS[key][1]} is used")
            continue
        got[key] = value
    return got, warnings


def _takes(key: str) -> str:
    values = OPTIONS[key][0]
    return " or ".join(values) if values else \
        f"a number of seconds from {GAP_RANGE[0]:g} to {GAP_RANGE[1]:g}" if key == "read_gap" else "a name"


def option_ok(key: str, value) -> bool:
    """Whether an option takes a value, as written in the config file or a state file."""
    if not isinstance(value, str) or not value:
        return False
    if key == "read_gap":
        try:
            return math.isfinite(float(value)) and GAP_RANGE[0] <= float(value) <= GAP_RANGE[1]
        except ValueError:
            return False
    return not OPTIONS[key][0] or value in OPTIONS[key][0]


def state_option(state: dict, key: str, kinds=(str,)):
    """A file's own setting from its state file, by the rules the config file's are read by: a value its key does not
    take is a warning naming the state file's key, and is not used."""
    if key not in state:
        return None
    value = state[key]
    if isinstance(value, kinds) and (kinds != (str,) or option_ok(key, value)):
        return value
    takes = "true or false" if kinds == (bool,) else _takes(key)
    if key not in _WARNED:  # once a run
        _WARNED.add(key)
        print(f"md2gdoc: the state file's {key} takes {takes}, not {value!r}; it is not used", file=sys.stderr)
    return None


_WARNED: set = set()  # the state file's keys this run has warned of


def ensure_config(path: Path) -> None:
    """The config file written complete where there is none; an older one gets the options it lacks appended, and no
    other line of it is touched."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(config_text(), encoding="utf-8")
        return
    text = path.read_text(encoding="utf-8")
    have = {m.group(1) for m in re.finditer(r"(?m)^#?[ \t]*([A-Za-z_][A-Za-z0-9_]*)[ \t]*:", text)}
    missing = [name for name in OPTIONS if name not in have]
    if missing:
        # A key's comment line the file still holds as its last line, the key's own line taken out below it, is not
        # written again, whichever of the missing keys it is, and that key comes first, below its comment (the live
        # run's M7: `read_gap`'s line taken out, the comment then stood twice)
        last = next((line for line in reversed(text.splitlines()) if line.strip()), "")
        lead = next((n for n in missing if last == f"# {OPTIONS[n][2]}"), None)
        add = "".join(("" if n == lead else f"# {OPTIONS[n][2]}\n") + f"{n}: {OPTIONS[n][1]}\n"
                      for n in sorted(missing, key=lambda n: n != lead))
        path.write_text(text + ("" if text.endswith("\n") or not text else "\n") + add, encoding="utf-8")


CONFIG: dict = {}  # the config file's options for this run, read by `main` where the config is in use


def uses_config(drive) -> bool:
    """Whether this run reads and writes the config file: a run that talks to Google, never a test's fake Drive, so
    a test never reads the user's config file nor writes one."""
    return drive is connect


def configure(args) -> None:
    """The config file read for this run, written first where there is none and the command may write (not a dry run,
    not `status`); a line it cannot take is a warning, and the defaults stand."""
    path = config_dir() / CONFIG_FILE
    if args.command not in ("status", "auto") and not getattr(args, "dry_run", False):
        try:
            ensure_config(path)
        except OSError as e:
            print(f"md2gdoc: {path} could not be written ({e}); the defaults are used", file=sys.stderr)
    try:
        got, warnings = read_config(path.read_text(encoding="utf-8")) if path.exists() else ({}, [])
    except (OSError, UnicodeDecodeError) as e:
        got, warnings = {}, [f"{path} could not be read ({e}); the defaults are used"]
    for line in warnings:
        print(f"md2gdoc: {line}", file=sys.stderr)
    CONFIG.update(got)
    if getattr(args, "account", None) is None and not os.environ.get("MD2GDOC_ACCOUNT") and \
            got.get("account", "default") != "default":
        args.account = got["account"]
    if getattr(args, "scope", None) is None and "scope" in got:
        args.scope = got["scope"]
    if "read_gap" in got:
        global READ_GAP
        READ_GAP = float(got["read_gap"])


def settings(args, state: dict) -> dict:
    """The writer's options for one file, by the precedence above: no flag sets one yet."""
    out = {}
    for name in ("tick",):
        out[name] = getattr(args, name, None) or state_option(state, name) or CONFIG.get(name) or OPTIONS[name][1]
    return out


# ---- auto (PT-051): an unattended run on a schedule. WHEN is a crontab line or one of a few English forms, each
# turned into a crontab line, which is what is kept and shown. On macOS the schedule is a launchd agent, one plist
# per file in ~/Library/LaunchAgents, whose StartCalendarInterval is the crontab line as dictionaries; the plist is
# the record, never the state file, which every clone reads. On any other platform nothing is installed and the
# line to add by hand is printed. What the schedule runs is `auto FILE --run`: a sync that opens no browser and, on a
# conflict, writes neither side. chadkit/work/PT-051.md has the sources and what no run has proven yet.

AUTO_PREFIX = "md2gdoc.auto."  # a label, and its plist's name, opens with it
AUTO_FILE, AUTO_WHEN = "MD2GDOC_AUTO_FILE", "MD2GDOC_AUTO_WHEN"  # in the plist's environment: the markers
AUTO_LOG, AUTO_OUT = "auto.log", "auto.out"  # in the profile's folder: one line per run; what launchd captured
AUTO_MOST = 600  # dictionaries in one plist; a guess that lets `*/5 9-17 * * 1-5` through, launchd names no limit
AUTO_TAIL = 65536  # bytes of the log read at a time, from its end
AUTO_WAITS = 50  # tenths of a second to wait for a label to be gone after its bootout
STD_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"  # a launchd job's PATH
WHEN_FORMS = ("`daily 3am`, `every day at 3:30pm`, `daily 15:30`, `weekdays 9am`, `weekends 10am`, `mon,thu 6pm`, "
              "`hourly`, `every 2 hours`, `every 15 minutes`, or a crontab line of five fields, `0 3 * * *` (a month "
              "or a day of the week may be one name, `jan`, `mon`; no `@daily`)")
# The five fields of a crontab line: its name, its range, its key in a StartCalendarInterval dictionary.
_CRON_FIELDS = (("minute", 0, 59, "Minute"), ("hour", 0, 23, "Hour"), ("day of month", 1, 31, "Day"),
                ("month", 1, 12, "Month"), ("day of week", 0, 7, "Weekday"))
_CRON_ITEM = re.compile(r"(\*|(\d+)(?:-(\d+))?)(?:/(\d+))?")
_MONTH_NAMES = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")  # 1 to 12
_DAY_NAMES = ("sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday")  # crontab's 0 to 6
_DAY_SETS = {"daily": "*", "every day": "*", "weekdays": "1-5", "weekends": "0,6"}
_CLOCK = re.compile(r"(\d{1,2})(?::(\d{2}))?(am|pm)?")


def when_to_cron(when: str) -> str:
    """WHEN as a crontab line: one given as such, checked, or one of the English forms; any other phrase is refused
    with the forms listed, never guessed."""
    text = " ".join(when.lower().split())

    def refuse(why: str = "") -> SystemExit:
        return SystemExit(f"md2gdoc: auto does not read {when!r} as a schedule{why}; it takes {WHEN_FORMS}")

    if len(text.split(" ")) == 5 and re.fullmatch(r"[0-9*,/-]+", text.split(" ")[0]):  # no English form opens so
        cron_sets(text)
        return text
    text = re.sub(r" ?, ?", ",", text)  # `mon, thu 6pm`
    if text in ("hourly", "every hour"):
        return "0 * * * *"
    if m := re.fullmatch(r"every (\d+) (hours|minutes)", text):
        n, unit = int(m.group(1)), m.group(2)
        whole = 24 if unit == "hours" else 60
        if n < 2 or n > whole // 2 or whole % n:  # `*/7` would leave a shorter gap at the end of each hour
            raise refuse(f" (`every N {unit}` takes an N that divides {whole}, 2 to {whole // 2}, so the runs are "
                         f"evenly spaced)")
        return f"0 */{n} * * *" if unit == "hours" else f"*/{n} * * * *"
    m = re.fullmatch(r"(daily|every day|weekdays|weekends|[a-z]+(?:,[a-z]+)*)(?: at)? (\S+)", text)
    if not m:
        raise refuse()
    if m.group(1) in _DAY_SETS:
        days = _DAY_SETS[m.group(1)]
    else:
        numbers = [next((i for i, name in enumerate(_DAY_NAMES) if word in (name, name[:3])), None)
                   for word in m.group(1).split(",")]
        if None in numbers:
            raise refuse(" (a day is `mon` to `sun`, or its full name)")
        days = ",".join(str(n) for n in sorted(set(numbers)))
    clock = _CLOCK.fullmatch(m.group(2))
    if not clock or (clock.group(3) is None and clock.group(2) is None):
        raise refuse(" (a time is `3am`, `3:30pm` or `15:30`)")
    hour, minute, half = int(clock.group(1)), int(clock.group(2) or 0), clock.group(3)
    if minute > 59 or (half and not 1 <= hour <= 12) or (not half and hour > 23):
        raise refuse(" (no such time of day)")
    if half:
        hour = hour % 12 + (12 if half == "pm" else 0)
    return f"{minute} {hour} * * {days}"


def cron_sets(cron: str) -> list[list[int] | None]:
    """The five fields of a crontab line, each its values in order, or None for any value: `*`, a number, a list
    `1,4`, a range `1-5`, a step `*/15` or `0-23/2`, and for a month or a day of the week one name, `jan` or `mon`,
    as crontab(5) has them. A field that names its whole range is any value, and weekday 7 is 0, Sunday. A line that
    is not that is refused, and so is a step larger than its field's range, `*/70`, which cron takes as the first
    value alone. Whether a day field was written `*` is `cron_either()`'s to say."""
    fields = cron.split()
    if len(fields) != 5:
        raise SystemExit(f"md2gdoc: a crontab line has five fields, minute, hour, day of month, month and day of "
                         f"week; {cron!r} has {len(fields)}")
    out: list[list[int] | None] = []
    for text, (name, low, high, _) in zip(fields, _CRON_FIELDS):
        names = {"month": _MONTH_NAMES, "day of week": tuple(day[:3] for day in _DAY_NAMES)}.get(name, ())
        if text.lower() in names:  # crontab(5): the first three letters, case does not matter
            text = str(names.index(text.lower()) + low)
        values: set[int] = set()
        for item in text.split(","):
            m = _CRON_ITEM.fullmatch(item)
            if not m:
                named = (f"; a name is the whole field, `{names[0]}`, never in a list or a range, as crontab(5) has "
                         f"it" if names else "")
                raise SystemExit(f"md2gdoc: crontab line {cron!r}: the {name} field's {item!r} is not `*`, a number, "
                                 f"a range `1-5` or a step `*/15`{named}")
            star, first, last, step = m.group(1) == "*", m.group(2), m.group(3), m.group(4)
            a, b = (low, high) if star else (int(first), int(last or first))
            if step is not None and (int(step) == 0 or not (star or last)):
                raise SystemExit(f"md2gdoc: crontab line {cron!r}: the {name} field's {item!r} has a step of 0, or "
                                 f"a step after one number; a step follows `*` or a range")
            if step is not None and int(step) > high - low:  # cron takes `*/70` as the first value alone
                raise SystemExit(f"md2gdoc: crontab line {cron!r}: the {name} field's {item!r} has a step larger "
                                 f"than the field's range, {low} to {high}; a step is at most {high - low}")
            if a > b or a < low or b > high:
                raise SystemExit(f"md2gdoc: crontab line {cron!r}: the {name} field's {item!r} is outside {low} to "
                                 f"{high}, or a range written high to low")
            values.update(range(a, b + 1, int(step or 1)))
        if name == "day of week":
            values, low, high = {v % 7 for v in values}, 0, 6
        out.append(None if len(values) == high - low + 1 else sorted(values))
    return out


def cron_either(cron: str) -> bool:
    """Whether the line's day of the month and day of the week are both restricted, which crontab(5)'s Note has as
    "are not *": cron then runs it when either matches, and when both match otherwise. `0 0 1-31 * 1` is such a
    line, and runs every day. A field that begins with `*` is a star to cron, `*/2` too: Vixie cron's entry.c sets
    DOM_STAR and DOW_STAR on the field's first character, so `0 0 */2 * 1` runs on the Mondays of odd days."""
    fields = cron.split()
    return not fields[2].startswith("*") and not fields[4].startswith("*")


def cron_dicts(cron: str) -> list[dict[str, int]]:
    """A crontab line as launchd's StartCalendarInterval: one dictionary per combination of the values its fields
    list, a field of any value giving no key, so `*/15 * * * *` is four dictionaries that start the job when cron
    would, and `0 * * * *` is one. Refused, since nothing here has measured launchd on them: a minute field of any
    value, every minute, whatever the other fields say (the dictionary would have no `Minute`); a day of the month
    together with a day of the week, neither a star to cron (either starts the job, in cron and in launchd); and more
    than AUTO_MOST dictionaries. Refused because launchd cannot hold it: both day fields naming days with one a step
    of `*`, `0 0 */2 * 1`, which cron runs when both match, while a dictionary with `Day` and `Weekday` starts the
    job when either does (launchd.plist(5))."""
    sets = cron_sets(cron)
    if sets[0] is None:
        raise SystemExit(f"md2gdoc: {cron!r} runs every minute of the hours it names, which auto does not schedule "
                         f"on macOS; name the minutes, as `*/2`, every 2 minutes, does")
    if cron_either(cron):
        raise SystemExit(f"md2gdoc: {cron!r} names a day of the month and a day of the week, and a run would start "
                         f"when either matches; auto does not schedule that on macOS: write one of them as `*`")
    if sets[2] is not None and sets[4] is not None:  # a step of `*` in one: cron wants both, launchd takes either
        raise SystemExit(f"md2gdoc: {cron!r} names a day of the month and a day of the week, one as a step of `*`, "
                         f"and cron starts a run only when both match; a launchd schedule starts one when either "
                         f"does, so auto does not schedule that on macOS: write one of them as `*`")
    keyed = [(key, values) for values, (_, _, _, key) in zip(sets, _CRON_FIELDS) if values is not None]
    count = 1
    for _, values in keyed:
        count *= len(values)
    if count > AUTO_MOST:
        raise SystemExit(f"md2gdoc: {cron!r} is {count} entries in a launchd schedule, one for each combination of "
                         f"the minutes, hours, days and months it lists; auto installs at most {AUTO_MOST}")
    return [dict(zip([key for key, _ in keyed], combo)) for combo in itertools.product(*(v for _, v in keyed))]


def next_run(cron: str, now: datetime.datetime) -> datetime.datetime | None:
    """The first time after `now`, both on the machine's clock, that the crontab line names; None when it names no
    date of the next eight years (`0 0 31 2 *`). As cron: with a day of the month and a day of the week, neither
    a star to cron, either (`cron_either()`)."""
    minutes, hours, days, months, weekdays = cron_sets(cron)
    either = cron_either(cron)
    day = now.date()
    for _ in range(8 * 366):
        on_day = days is None or day.day in days
        on_weekday = weekdays is None or (day.weekday() + 1) % 7 in weekdays
        if (months is None or day.month in months) and ((on_day or on_weekday) if either else (on_day and on_weekday)):
            for hour in range(24) if hours is None else hours:
                for minute in range(60) if minutes is None else minutes:
                    at = datetime.datetime.combine(day, datetime.time(hour, minute))
                    if at > now:
                        return at
        day += datetime.timedelta(days=1)
    return None


def auto_path(md: Path) -> Path:
    """The file's absolute path in the file system's own spelling, so `Tasks.md` and `tasks.md`, one file on a Mac's
    disk, are one schedule and one name in the log. `Path.resolve()` keeps the case that was typed; on macOS the
    file system is asked, through fcntl's F_GETPATH (fcntl(2)). A file that is gone has its folder asked, and its
    name kept as typed."""
    full = md.resolve()
    if sys.platform != "darwin":
        return full
    import fcntl

    for path, tail in ((full, None), (full.parent, full.name)):
        if not hasattr(fcntl, "F_GETPATH"):
            break
        try:
            fd = os.open(path, os.O_RDONLY)
        except OSError:
            continue
        try:
            own = Path(os.fsdecode(fcntl.fcntl(fd, fcntl.F_GETPATH, bytes(1024)).split(b"\0", 1)[0]))
        except OSError:
            return full
        finally:
            os.close(fd)
        return own / tail if tail else own
    return full


def auto_label(full: Path) -> str:
    """The launchd label of a file's schedule: the file's name without `.md`, cut to letters, digits, `-` and `_`,
    and the first eight hex digits of the SHA-256 of its absolute path, so two files of one name do not meet."""
    name = full.name[:-3] if full.name.lower().endswith(".md") else full.name
    stem = re.sub(r"[^A-Za-z0-9_-]", "", name) or "file"
    return f"{AUTO_PREFIX}{stem}.{hashlib.sha256(str(full).encode('utf-8')).hexdigest()[:8]}"


def auto_program(environ, executable: str, script: Path) -> list[str]:
    """What a schedule runs to start this script, every element absolute: under `uv`, which sets `UV` to its own
    path, `uv run --script SCRIPT`; else this run's interpreter and the script. Refused when the path is not
    absolute or is in uv's cache, a folder uv rebuilds, since the schedule would then run a file that is gone."""
    uv = environ.get("UV")
    program = [uv, "run", "--script", str(script)] if uv else [executable, str(script)]
    caches = [Path(environ[key]) / tail for key, tail in (("UV_CACHE_DIR", ""), ("XDG_CACHE_HOME", "uv"))
              if environ.get(key)] + [Path.home() / ".cache" / "uv"]
    for part in (program[0], str(script)):
        if not part or not os.path.isabs(part) or any(Path(part).is_relative_to(cache) for cache in caches):
            raise SystemExit(f"md2gdoc: auto cannot schedule {part or 'this interpreter'!r}: a schedule needs an "
                             f"absolute path that stays, not one in uv's cache; run md2gdoc as the installed command "
                             f"(`uv tool install`), with `uv run --script`, or with a Python of your own")
    return program


def auto_env(environ, program: list[str]) -> dict[str, str]:
    """The environment a schedule's run needs beyond launchd's: uv's folder ahead of the standard PATH, for uv's
    own lookups, and the two variables that say where the config directory is, each when set at install."""
    env = {"PATH": f"{os.path.dirname(program[0])}:{STD_PATH}"} if environ.get("UV") else {}
    for key in ("MD2GDOC_CONFIG_DIR", "XDG_CONFIG_HOME"):
        if environ.get(key):
            env[key] = environ[key]
    return env


def auto_plist(label: str, full: Path, cron: str, command: list[str], env: dict[str, str], cwd: str,
               out_path: str) -> dict:
    """The launchd agent of one file's schedule. The markers `--list` and `--off` know their own entries by are the
    label's prefix and, in the environment, the file's absolute path and the crontab line. No RunAtLoad and no
    StartInterval: the job starts at the times of the crontab line alone."""
    dicts = cron_dicts(cron)
    return {"Label": label, "ProgramArguments": command, "WorkingDirectory": cwd,
            "EnvironmentVariables": {**env, AUTO_FILE: str(full), AUTO_WHEN: cron},
            "StartCalendarInterval": dicts[0] if len(dicts) == 1 else dicts,
            "StandardOutPath": out_path, "StandardErrorPath": out_path}


def _schtasks_when(cron: str) -> str | None:
    """A crontab line as `schtasks /create` options, for the shapes its /sc types hold; None for any other."""
    minutes, hours, days, months, weekdays = cron_sets(cron)
    fields = cron.split()
    if cron_either(cron) or days is not None or months is not None or minutes is None:
        return None
    if len(minutes) == 1 and hours is not None and len(hours) == 1:
        at = f"/st {hours[0]:02d}:{minutes[0]:02d}"
        if weekdays is None:
            return f"/sc DAILY {at}"
        return f"/sc WEEKLY /d {','.join(_DAY_NAMES[day][:3].upper() for day in weekdays)} {at}"
    if weekdays is not None:
        return None
    if len(minutes) == 1 and hours is None:
        return f"/sc HOURLY /st 00:{minutes[0]:02d}"
    step = re.fullmatch(r"\*/(\d+)", fields[1])
    if len(minutes) == 1 and step and 24 % int(step.group(1)) == 0:
        return f"/sc HOURLY /mo {step.group(1)} /st 00:{minutes[0]:02d}"
    step = re.fullmatch(r"\*/(\d+)", fields[0])
    if step and hours is None and 60 % int(step.group(1)) == 0:
        return f"/sc MINUTE /mo {step.group(1)} /st 00:00"
    return None


def auto_by_hand(platform: str, cron: str, command: list[str], env: dict[str, str], cwd: str, name: str) -> str | None:
    """Where md2gdoc installs no schedule: the line to add by hand. Windows, the `schtasks` command, or None when
    the crontab line is of a shape its schedule types do not hold; any other platform, the crontab line, the
    run started from the folder `auto` was run in."""
    if platform == "win32":
        when = _schtasks_when(cron)
        if when is None:
            return None
        import subprocess

        run = subprocess.list2cmdline(command).replace('"', '\\"')
        return f'schtasks /create /tn "md2gdoc auto {name}" {when} /tr "{run}"'
    sets = "".join(f"{key}={shlex.quote(value)} " for key, value in env.items())
    # a `%` in a crontab command is a line break unless escaped (crontab(5))
    return f"{cron} cd {shlex.quote(cwd)} && {'env ' + sets if sets else ''}{shlex.join(command)}".replace("%", "\\%")


def _launchctl(*args: str) -> tuple[int, str]:
    import subprocess

    done = subprocess.run(["/bin/launchctl", *args], capture_output=True, text=True, errors="replace")
    return done.returncode, done.stdout


class Scheduler:
    """The machine's scheduler as `auto` uses it: the platform, the folder the plists are in, and the calls to
    `launchctl`, of which only the exit code is read, and of `launchctl error CODE` the text. The tests pass one
    with another platform, a temporary folder and a `launchctl` that records its calls, so no test loads a job."""

    def __init__(self, platform: str | None = None, folder: Path | None = None, launchctl=None,
                 uid: int | None = None, sleep=time.sleep):
        self.platform = platform or sys.platform
        self.folder = folder or Path.home() / "Library" / "LaunchAgents"
        self.launchctl = launchctl or _launchctl
        self.uid = uid if uid is not None else getattr(os, "getuid", lambda: 0)()
        self.sleep = sleep

    def name(self) -> str:
        return {"darwin": "macOS", "win32": "Windows", "linux": "Linux"}.get(self.platform, self.platform)

    def plist_path(self, label: str) -> Path:
        return self.folder / f"{label}.plist"

    def entry(self, label: str) -> dict | None:
        """The schedule of that label, when its plist is one md2gdoc wrote: the prefix in its name, the same Label
        inside, and the file's path among its environment variables. Any other plist is nobody's to touch here."""
        path = self.plist_path(label)
        if not path.name.startswith(AUTO_PREFIX) or not path.is_file():
            return None
        try:
            with open(path, "rb") as f:
                plist = plistlib.load(f)
            env = plist["EnvironmentVariables"]
            if plist["Label"] != label or not isinstance(env[AUTO_FILE], str):
                return None
            return {"label": label, "plist": str(path), "file": env[AUTO_FILE], "schedule": str(env.get(AUTO_WHEN, "")),
                    "out": plist.get("StandardOutPath")}
        except Exception:  # not a plist, or not one of this shape: not md2gdoc's
            return None

    def entries(self) -> list[dict]:
        found = [self.entry(path.name[:-len(".plist")]) for path in sorted(self.folder.glob(AUTO_PREFIX + "*.plist"))]
        return [entry for entry in found if entry]

    def target(self, label: str) -> str:
        return f"gui/{self.uid}/{label}"

    def loaded(self, label: str) -> bool:
        return self.launchctl("print", self.target(label))[0] == 0

    def _do(self, verb: str, *args: str) -> None:
        code = self.launchctl(verb, *args)[0]
        if code:
            why = self.launchctl("error", str(code))[1].strip() or str(code)
            raise SystemExit(f"md2gdoc: `launchctl {verb} {' '.join(args)}` failed ({why})")

    def _bootout(self, label: str) -> None:
        """Unload the label and wait until it is gone, AUTO_WAITS tenths of a second at most; a label still loaded
        then is a failure, since the caller's next step is a bootstrap of that label or its plist's removal."""
        self._do("bootout", self.target(label))
        for _ in range(AUTO_WAITS):  # the manual does not say the job is gone when bootout returns
            if not self.loaded(label):
                return
            self.sleep(0.1)
        if self.loaded(label):
            raise SystemExit(f"md2gdoc: {label} is still loaded {AUTO_WAITS // 10} seconds after `launchctl bootout "
                             f"{self.target(label)}` returned")

    def install(self, label: str, data: bytes) -> None:
        """Load the plist, written for the user alone to write; a label already loaded is unloaded first, with its
        own plist still in place. A failure exits 1 and leaves the schedule that was there before, loaded, or
        nothing installed, and the message says which. The new plist is written beside the old one before the
        unload, so a folder or a disk that takes no write fails while the old job is still loaded."""
        path = self.plist_path(label)
        beside = path.with_name(path.name + ".new")  # not a `.plist`, so never one of `entries()`
        old = path.read_bytes() if path.is_file() else None
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self._write_beside(beside, data)
        except OSError as e:
            now = "the schedule that was there before is as it was" if old is not None else "nothing is installed"
            raise SystemExit(f"md2gdoc: {path} was not written ({e}); nothing was changed, so {now}") from None
        try:
            if self.loaded(label):
                self._bootout(label)
            os.replace(beside, path)
            self._do("bootstrap", f"gui/{self.uid}", str(path))
        except (SystemExit, OSError) as e:
            why = e.code if isinstance(e, SystemExit) else f"md2gdoc: {path} was not written ({e})"
            raise SystemExit(f"{why}; {self._put_back(label, old)}") from None
        finally:
            self._unlink(beside)

    @staticmethod
    def _unlink(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass  # a `.new` file left behind is not a `.plist`: nothing reads it, the next install writes over it

    def _write_beside(self, beside: Path, data: bytes) -> None:
        """The plist's content in the file beside it, whole, mode 0644, since a configuration file "must disallow
        group and world writes" (launchctl(1)); a write that fails leaves no such file."""
        try:
            beside.write_bytes(data)
            beside.chmod(0o644)
        except OSError:
            self._unlink(beside)
            raise

    def _write(self, path: Path, data: bytes) -> None:
        """The plist, whole or not at all: written beside itself and moved into place."""
        beside = path.with_name(path.name + ".new")
        try:
            self._write_beside(beside, data)
            os.replace(beside, path)
        finally:
            self._unlink(beside)

    def _put_back(self, label: str, old: bytes | None) -> str:
        """After a failed install: the plist that was there before, loaded again, or no plist. What is true now, as
        the words the failure's message ends with. An old plist still in place is loaded as it is, not written
        again, so a disk that takes no write does not cost the schedule."""
        path = self.plist_path(label)
        try:
            if old is not None:
                if not path.is_file() or path.read_bytes() != old:
                    self._write(path, old)
                if self.loaded(label) or self.launchctl("bootstrap", f"gui/{self.uid}", str(path))[0] == 0:
                    return "the schedule that was there before is unchanged and loaded"
            path.unlink(missing_ok=True)
        except OSError as e:
            return f"{path} could not be put right ({e}): remove it by hand, or it is loaded at the next login"
        if self.loaded(label):  # its plist is gone, so the next login does not bring it back
            self.launchctl("bootout", self.target(label))
        was = " the schedule that was there before could not be loaded again and is removed;" if old else ""
        return f"{was} nothing is installed now".strip()

    def remove(self, label: str) -> None:
        """Unload the label, then remove its plist; a label still loaded after the wait keeps its plist, the record
        of a job that still runs. A label loaded with no plist, one removed by hand, is unloaded."""
        path = self.plist_path(label)
        if self.loaded(label):
            try:
                self._bootout(label)
            except SystemExit as e:
                kept = f"; {path} is left in place, the schedule is not removed" if path.exists() else ""
                raise SystemExit(f"{e.code}{kept}") from None
        path.unlink(missing_ok=True)


def log_run(args, code: int, reason: str, message: str) -> None:
    """One line for one unattended run, appended to the profile's log, since nobody watches a schedule's terminal:
    a JSON object of the time on this machine's clock with its offset, the file's absolute path, the exit code, the
    reason word and the prose. A log that cannot be written is said on stderr and changes nothing else."""
    path = profile_dir(args.account) / AUTO_LOG
    line = {"time": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "file": str(auto_path(Path(args.file))), "exit": code, "reason": reason, "message": message}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"md2gdoc: the run was not logged in {path} ({e})", file=sys.stderr)


def last_run(log: Path, full: Path) -> dict | None:
    """The last line of the log that is about this file, the log read from its end, AUTO_TAIL bytes at a time, since
    it only grows; a line that is not one `log_run` wrote is passed over."""
    try:
        with open(log, "rb") as f:
            at, rest = f.seek(0, os.SEEK_END), b""
            while at > 0:
                size = min(AUTO_TAIL, at)
                at -= size
                f.seek(at)
                lines = (f.read(size) + rest).split(b"\n")
                rest = lines.pop(0) if at else b""  # the first may be the end of a line the next read begins
                for text in reversed(lines):
                    try:
                        line = json.loads(text)
                    except ValueError:  # a bad line, bytes that are not UTF-8 among them
                        continue
                    if isinstance(line, dict) and line.get("file") == str(full):
                        return line
    except OSError:
        pass
    return None


def cmd_auto(args, drive, scheduler) -> int:
    if sum((args.when is not None, args.off, args.list, args.run)) > 1:
        raise SystemExit("md2gdoc: auto takes one of WHEN, --off, --list and --run")
    if args.list and args.file:
        raise SystemExit("md2gdoc: auto --list takes no FILE; it lists every md2gdoc schedule on this machine")
    if not args.list and not args.file:
        raise SystemExit("md2gdoc: auto needs FILE, or --list")
    if args.when is None and not args.list and not Path(args.file).exists():
        try:  # `auto "daily 3am"`: the one argument is taken as FILE
            when_to_cron(args.file)
        except SystemExit:
            pass
        else:
            raise SystemExit(f"md2gdoc: auto needs FILE before WHEN: {args.file!r} is a schedule and no file of that "
                             f"name exists; `auto FILE {shlex.quote(args.file)}` installs it")
    if args.run:
        return _auto_run(args, drive)
    sched = scheduler()
    if args.list:
        return _auto_list(args, sched)
    if args.when is not None:
        return _auto_install(args, sched)
    if args.off:
        return _auto_off(args, sched)
    return _auto_show(args, sched)


def _auto_run(args, drive) -> int:
    """The unattended run, what a schedule runs: `cmd_sync` in one pass, with no browser login and no write on a
    conflict, and whatever the end, a line in the log (`_finish` writes it for a result, this for an error)."""
    args.unattended = True

    def no_login(account, scope):
        return drive(account, scope, login=False)

    try:
        return cmd_sync(args, no_login)
    except SystemExit as e:
        if isinstance(e.code, str) and not args.dry_run:
            log_run(args, EXIT_ERROR, "error", e.code)
        raise
    except Exception as e:  # a Google error, which `cli` prints as one line, or a bug, whose traceback launchd keeps
        if not args.dry_run:
            log_run(args, EXIT_ERROR, "error", f"md2gdoc: {type(e).__name__}: {e}")
        raise


def _auto_install(args, sched: Scheduler) -> int:
    md = Path(args.file)
    state = load_state(md)  # a file with no Doc has nothing to sync; a group's other file names its lead file
    out = _out(args, md, state)
    cron = when_to_cron(args.when)
    at = next_run(cron, datetime.datetime.now())
    if at is None:
        raise SystemExit(f"md2gdoc: {cron!r} names no date in the next eight years")
    full, cwd = auto_path(md), os.getcwd()
    account = args.account or os.environ.get("MD2GDOC_ACCOUNT")
    program = auto_program(os.environ, sys.executable, Path(__file__).resolve())
    env = auto_env(os.environ, program)
    # the file as it was typed, from the folder it was typed in, so the footer and the messages read as by hand
    run = ["auto", args.file, "--run", *(["--account", account] if account else [])]
    out.update(schedule=cron, next_run=at.isoformat(timespec="minutes"))
    if sched.platform != "darwin":
        if sched.platform == "win32":  # schtasks sets no folder to start in, so the file by its absolute path
            run[1] = str(full)
        line = auto_by_hand(sched.platform, cron, program + run, env, cwd, md.name)
        how = "run this once, as you" if sched.platform == "win32" else "add this line to `crontab -e`"
        errors = [f"auto installs a schedule on macOS only; on {sched.name()}, {how}:"]
        if line is None:
            errors = [f"auto installs a schedule on macOS only, and `schtasks` has no one line for {cron!r}; make a "
                      f"task in Task Scheduler that runs: {' '.join(program + run)}"]
        elif sched.platform == "win32" and (shell := [key for key in env if key != "PATH"]):
            errors.append(f"({', '.join(shell)} is set in this shell; the task reads it only as a user variable)")
        return _finish(args, out, EXIT_ERROR, "by_hand", line=line, installed=False, errors=errors,
                       lines=[line] if line else [])
    label = auto_label(full)
    path = sched.plist_path(label)
    if path.exists() and not sched.entry(label):
        raise SystemExit(f"md2gdoc: {path} is not a schedule md2gdoc wrote; auto leaves it alone")
    _same_file(sched.entry(label), full)
    profile = Path(os.path.abspath(profile_dir(args.account)))
    data = plistlib.dumps(auto_plist(label, full, cron, program + run, env, cwd, str(profile / AUTO_OUT)),
                          sort_keys=False)
    out.update(label=label, plist=str(path), replaced=path.exists(), log=str(profile / AUTO_LOG))
    when = f"{cron}, next {at:%a %Y-%m-%d %H:%M}, or, by launchd.plist(5), at the next wake when the Mac sleeps then"
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "scheduled", installed=False, plist_text=data.decode("utf-8"), lines=[
            f"would {'replace' if path.exists() else 'write'} {path} and load it as {label}: {who(md, state)} "
            f"synced at {when}", data.decode("utf-8").rstrip("\n")])
    profile.mkdir(parents=True, exist_ok=True)  # launchd's output file goes there, before any run made the folder
    sched.install(label, data)
    return _finish(args, out, EXIT_OK, "scheduled", installed=True, lines=[
        f"scheduled {who(md, state)}: {when} ({path})",
        f"each run adds a line to {profile / AUTO_LOG}; `auto {md}` shows the last, `auto {md} --off` removes the "
        f"schedule"])


def _auto_out(args, file: str | None) -> dict:
    return {"command": args.command, "file": file, "dry_run": bool(args.dry_run)}


def _no_scheduler(sched: Scheduler, what: str) -> SystemExit:
    return SystemExit(f"md2gdoc: auto installs a schedule on macOS only, so on {sched.name()} it has none to {what}; "
                      f"a line added by hand is yours to {what}")


def _same_file(entry: dict | None, full: Path) -> None:
    """Refuse a schedule whose marker names another file: two paths of one label, which the eight hex digits of
    the hash allow, so neither file's command replaces or removes the other's schedule."""
    if entry and entry["file"] != str(full):
        raise SystemExit(f"md2gdoc: {entry['plist']} is the schedule of {entry['file']}, not of {full}: the two "
                         f"paths have one label, {entry['label']}; auto leaves it alone")


def _auto_off(args, sched: Scheduler) -> int:
    md = Path(args.file)
    if sched.platform != "darwin":
        raise _no_scheduler(sched, "remove")
    full = auto_path(md)
    label = auto_label(full)
    path = sched.plist_path(label)
    entry = sched.entry(label)
    out = _auto_out(args, str(md))
    if entry is None:
        if path.exists():
            raise SystemExit(f"md2gdoc: {path} is not a schedule md2gdoc wrote; auto leaves it alone")
        if not args.dry_run and sched.loaded(label):  # its plist was removed by hand and the job left loaded
            sched.remove(label)
            return _finish(args, out, EXIT_OK, "unscheduled", removed=True, label=label, lines=[
                f"unloaded {md}'s schedule, {label}, which was loaded with its plist {path} gone"])
        return _finish(args, out, EXIT_OK, "no_schedule", lines=[f"{md}: no schedule to remove{_lead_hint(md)}"])
    _same_file(entry, full)
    out.update(schedule=entry["schedule"], label=label, plist=str(path))
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "unscheduled", removed=False,
                       lines=[f"would unload {label} and remove {path}"])
    sched.remove(label)
    return _finish(args, out, EXIT_OK, "unscheduled", removed=True,
                   lines=[f"removed {md}'s schedule, {entry['schedule']} ({path}); the log keeps its runs"])


def _lead_hint(md: Path) -> str:
    lead = None if state_path(md).exists() else lead_of(md)
    return f"; it is in {lead}'s file group, whose schedule is on {lead}" if lead else ""


def _auto_show(args, sched: Scheduler) -> int:
    """`auto FILE`: the file's schedule, and the last unattended run from the log, which a line added by hand on
    another platform writes too. A dry run asks launchd nothing, so it does not say whether the job is loaded."""
    md = Path(args.file)
    full = auto_path(md)
    out = _auto_out(args, str(md))
    entry = sched.entry(auto_label(full)) if sched.platform == "darwin" else None
    log = Path(entry["out"]).with_name(AUTO_LOG) if entry and entry["out"] else profile_dir(args.account) / AUTO_LOG
    last = last_run(log, full)
    out.update(schedule=entry and entry["schedule"], last_run=last, log=str(log))
    if entry:
        loaded = None if args.dry_run else sched.loaded(entry["label"])
        try:
            at = next_run(entry["schedule"], datetime.datetime.now())
        except SystemExit:  # a plist whose crontab line was edited by hand into something else
            at = None
        out.update(label=entry["label"], plist=entry["plist"], loaded=loaded,
                   next_run=at and at.isoformat(timespec="minutes"))
        state = "" if loaded is not False else (f"; not loaded, so it does not run: `launchctl bootstrap "
                                                f"gui/{sched.uid} {entry['plist']}` loads it")
        lines = [f"{md}: {entry['schedule']}, next {f'{at:%a %Y-%m-%d %H:%M}' if at else 'run unknown'} "
                 f"({entry['plist']}){state}"]
    elif sched.platform != "darwin":
        lines = [f"{md}: auto installs a schedule on macOS only; on {sched.name()} the schedule is the line added by "
                 f"hand"]
    else:
        lines = [f"{md}: no schedule{_lead_hint(md)}"]
    if last:
        lines.append(f"last run {last.get('time')}: exit {last.get('exit')}, {last.get('reason')}: "
                     f"{last.get('message')}")
    else:
        lines.append(f"no run of it in {log}")
    return _finish(args, out, EXIT_OK, "schedule" if entry else "no_schedule", lines=lines)


def _auto_list(args, sched: Scheduler) -> int:
    if sched.platform != "darwin":
        raise _no_scheduler(sched, "list")
    found = sorted(sched.entries(), key=lambda entry: entry["file"])
    for entry in found:
        entry.pop("out")
        entry["loaded"] = None if args.dry_run else sched.loaded(entry["label"])
    lines = [f"{entry['schedule']}  {entry['file']}  ({entry['label']}"
             f"{', not loaded' if entry['loaded'] is False else ''})" for entry in found]
    return _finish(args, _auto_out(args, None), EXIT_OK, "schedules", schedules=found,
                   lines=lines or [f"no md2gdoc schedule in {sched.folder}"])


def version_string() -> str:
    """`md2gdoc 0.1.0`, and on a run from md2gdoc's own git checkout, its commit and date, `md2gdoc 0.1.0
    (abc1234 2026-11-12)`, which the version alone cannot say. The checkout is md2gdoc's when git tracks this file at
    the root of a repository whose pyproject.toml names md2gdoc, so a copy committed to another repository never
    reports that repository's commit. Any git failure: no commit."""
    import subprocess

    here = Path(__file__).resolve()  # through a symlink on PATH to the checkout's file
    build = None
    try:
        def git(*a: str) -> subprocess.CompletedProcess:
            return subprocess.run(["git", "-C", str(here.parent), *a], capture_output=True, text=True,
                                  errors="replace", timeout=5)

        top = git("rev-parse", "--show-toplevel")
        root = Path(top.stdout.strip()).resolve() if top.returncode == 0 and top.stdout.strip() else None
        own = root == here.parent and 'name = "md2gdoc"' in (root / "pyproject.toml").read_text(encoding="utf-8")
        if own and git("ls-files", "--error-unmatch", here.name).returncode == 0:
            proc = git("log", "-1", "--format=%h %ad", "--date=short")
            build = proc.stdout.strip() if proc.returncode == 0 else None
    except (OSError, UnicodeDecodeError, subprocess.TimeoutExpired):  # OSError: no git, no pyproject.toml
        pass
    return f"md2gdoc {__version__} ({build})" if build else f"md2gdoc {__version__}"


class _Version(argparse.Action):
    """`--version`: the string computed only when asked for, so building the parser never runs git."""

    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(option_strings, dest, nargs=0, default=argparse.SUPPRESS,
                         help="show the version and, run from md2gdoc's git checkout, the commit and its date")

    def __call__(self, parser, namespace, values, option_string=None):
        print(version_string())
        parser.exit()


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # usage errors exit 1, as `--help` says; 2 is a conflict
        self.print_usage(sys.stderr)
        raise SystemExit(f"md2gdoc: {message}")


def main(argv: list[str] | None = None, drive=connect, scheduler=Scheduler) -> int:
    """Parse and run one command. `drive` makes the Drive and `scheduler` the machine's scheduler, each called only
    by a command that needs it; the tests pass a fake of each."""
    prog = Path(sys.argv[0]).name or "md2gdoc"  # md2gdoc.py when run as the file, md2gdoc as the installed command
    parser = _Parser(prog=prog, description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action=_Version)
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")
    for name, fn, what in (("init", cmd_init, "create the Doc and the state file"),
                           ("pull", cmd_pull, "carry the Doc's changes onto the file"),
                           ("push", cmd_push, "write the file's changes to the Doc"),
                           ("sync", cmd_sync, "merge both sides' changes, write the file, push the Doc"),
                           ("status", cmd_status, "which side changed")):
        p = sub.add_parser(name, help=what)
        p.add_argument("file", help="the markdown file")
        p.add_argument("--dry-run", action="store_true", help="say what would happen; change nothing")
        p.add_argument("--json", action="store_true", help="one JSON object on stdout instead of prose")
        p.add_argument("--account", metavar="NAME",
                       help="the profile to use (default: $MD2GDOC_ACCOUNT, else default)")
        p.add_argument("--scope", choices=SCOPES, help="the Google scope for a profile's first login (default: "
                       "drive.file); remembered in its token")
        if name == "init":
            p.add_argument("more", nargs="*", metavar="MORE", help="more markdown files for the same Doc, a file "
                           "group; every later command names FILE alone")
            p.add_argument("--name", help="the Doc's title (default: the file's name without .md)")
            p.add_argument("--folder", help="Drive folder id to create the Doc in")
            p.add_argument("--doc", metavar="ID", help="attach FILE to the Doc with this id instead of creating one")
        if name == "pull":
            p.add_argument("--force", action="store_true", help="overwrite the file even if it changed")
        if name != "status":
            p.add_argument("--no-footer", action="store_true",
                           help="no footer naming the other side at the end of the file and the Doc; remembered")
        if name in ("push", "sync"):
            p.add_argument("--edits-only", action="store_true",
                           help="write the Doc by edits alone: a file synced md2gdoc 0.1.0's way refuses a whole "
                                "replace and holds back its upgrade until --replace, one synced 0.2.0's way refuses "
                                "what avoid_whole_replace false would replace; remembered")
            p.add_argument("--replace", action="store_true",
                           help="write FILE to the Doc whole this once, its comments put back: the way out of a "
                                "refusal, and for an edits-only file the whole replace it refuses")
        p.set_defaults(fn=fn)
    p = sub.add_parser("auto", help="a schedule for an unattended run: install, show, remove, list")
    p.add_argument("file", nargs="?", help="the markdown file; a file group's lead file")
    p.add_argument("when", nargs="?", metavar="WHEN", help="install or replace the schedule: the five fields of "
                   "a crontab line, \"0 3 * * *\", or English, \"daily 3am\"; without it, show the schedule and its "
                   "last run")
    p.add_argument("--off", action="store_true", help="remove the file's schedule")
    p.add_argument("--list", action="store_true", help="every md2gdoc schedule on this machine; no FILE")
    p.add_argument("--run", action="store_true", help="what a schedule runs: a sync that opens no browser, writes "
                   "neither the file nor the Doc on a conflict, and adds a line to the profile's auto.log")
    p.add_argument("--dry-run", action="store_true", help="say what would happen; change nothing")
    p.add_argument("--json", action="store_true", help="one JSON object on stdout instead of prose")
    p.add_argument("--account", metavar="NAME", help="the profile to use (default: $MD2GDOC_ACCOUNT, else default); "
                   "a schedule keeps the one it was installed with")
    p.set_defaults(fn=lambda args, drive: cmd_auto(args, drive, scheduler), scope=None)
    args = parser.parse_args(argv)
    CONFIG.clear()
    _WARNED.clear()
    if uses_config(drive):
        configure(args)
    try:
        return args.fn(args, drive)
    except SystemExit as e:  # a setup or state error raised as a message: the same object, exit 1
        if not args.json or not isinstance(e.code, str):
            raise
        print(json.dumps(error_object(e.code, argv if argv is not None else sys.argv[1:]), ensure_ascii=False))
        return EXIT_ERROR


def cli() -> None:
    """The entry point, for `python md2gdoc.py` and for the `md2gdoc` command `uv tool install` makes."""
    for stream in (sys.stdout, sys.stderr):  # UTF-8 whatever the console's code page (Windows), so diffs print
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors=stream.errors)
    try:
        sys.exit(main())
    except Exception as e:  # a Google error is one line, not a traceback; anything else is a bug
        if type(e).__name__ != "HttpError":
            raise
        if "--json" in sys.argv[1:]:
            print(json.dumps(error_object(f"md2gdoc: Google error: {e}", sys.argv[1:]), ensure_ascii=False))
            sys.exit(EXIT_ERROR)
        sys.exit(f"md2gdoc: Google error: {e}")


if __name__ == "__main__":
    cli()
