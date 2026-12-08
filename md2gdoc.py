#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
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
it (`sync_b`, `pull_b`, `push_cmd_b`); one of rules 1 by release A's paths. Until the writer is built no command
makes a state of rules 2 (`TAKE_OVER`), so every state a user has is synced by release A's paths.
The Google client libraries are imported only on the auth path, so the text layer and the tests run
without them.
"""

from __future__ import annotations

import argparse
import codecs
import collections
import datetime
import difflib
import hashlib
import html.entities
import itertools
import json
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

# The one version string (PT-048): pyproject.toml reads it, `--version` prints it, a release sets it (README, Release).
__version__ = "0.1.0"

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
# is synced by release A's paths, frozen, until a run ends in sync on both sides (`take_over`, R9).
RULES_B = 2
# Whether a sync of release A's paths that ends in sync on both sides takes its state over to rules 2 (`take_over`,
# PD-005 R9). Off, so no command a user can run makes a state of rules 2: R9 makes the take-over one announced whole
# replace of the Doc from the file as written, which is the writer's (R6, release B part 2), and the carry is proven
# only on a Doc in that form; on a Doc that release A's init and push wrote, code as code runs, it stops or
# conflicts where release A carries (tests/test_release_b.py, `KnownGapTakeOver`). Part 2 turns it on with its writer.
TAKE_OVER = False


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

    __slots__ = ("type", "tag", "nesting", "content", "info", "markup", "attrs", "map", "children", "level")

    def __init__(self, kind: str, tag: str, nesting: int):
        self.type, self.tag, self.nesting = kind, tag, nesting
        self.content = self.info = self.markup = ""
        self.attrs: dict = {}
        self.map: list | None = None
        self.children: list | None = None
        self.level = 0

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
                    content = state.src[pos:begin].replace("\n", " ")
                    if content.startswith(" ") and content.endswith(" ") and any(c != " " for c in content):
                        content = content[1:-1]
                    token.content = content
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
FRONT = re.compile(r"\A---[ \t]*\n(?:.*\n)*?(?:---|\.\.\.)[ \t]*(?:\n|\Z)")
NONE = frozenset()
TAGS = {"b": "strong", "strong": "strong", "i": "em", "em": "em", "s": "s", "del": "s", "code": "code"}
TAG = re.compile(r"<(/?)(b|strong|i|em|s|del|code)>")  # the inline tags Google reads as styles
BREAK = "\n"


def _inline(node):
    """The tokens of one inline node, and the file-only parts found in it."""
    out, styles, links, only = [], [], [None], []

    def add(text, extra=()):
        for m in WORD.finditer(text):
            t = m.group(0)
            if t.isspace():
                out.append((" ", NONE, None))
            else:
                out.append((t, frozenset(styles + list(extra)), links[-1]))

    for ch in node.children or []:
        t = ch.type
        if t == "text":
            add(ch.content)
        elif t == "code_inline":
            add(ch.content, ["code"])
        elif t == "softbreak":
            out.append((" ", NONE, None))
        elif t == "hardbreak":
            out.append((BREAK, NONE, None))
        elif t == "html_inline":
            only.append(ch.content)
            m = TAG.fullmatch(ch.content.lower())
            if m and not m.group(1):
                styles.append(TAGS[m.group(2)])
            elif m and TAGS[m.group(2)] in styles:
                styles.remove(TAGS[m.group(2)])
        elif t == "image":
            out.append(("￼", frozenset(["image"]), None))
            add(ch.content, ["image"])
        elif t == "link_open":
            links.append(ch.attrGet("href"))
        elif t == "link_close":
            links.pop()
        elif t.endswith("_open"):
            styles.append(t[:-5])
        elif t.endswith("_close") and t[:-6] in styles:
            styles.remove(t[:-6])
    res = []
    for x in out:
        if x[0] == " " and (not res or res[-1][0] in (" ", BREAK)):
            continue
        if x[0] == BREAK and res and res[-1][0] == " ":
            res.pop()
        res.append(x)
    while res and res[-1][0] in (" ", BREAK):
        res.pop()
    return res, only


def units(text: str):
    """The units of a text, in order, and the text's lines."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").removeprefix("\ufeff")
    lines = text.split("\n")
    out, skip = [], 0
    front = FRONT.match(text)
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
            j, cells = i + 1, []
            while toks[j].type != "tr_close":
                if toks[j].type == "inline":
                    cells += _inline(toks[j])[0] + [("|", frozenset(["cell"]), None)]
                j += 1
            m = list(t.map)
            if toks[i - 1].type == "thead_open":
                m[1] += 1
            out.append({"kind": ("row", "", "", quote, depth), "map": m, "tokens": cells, "only": []})
            i = j
        elif ty in ("paragraph_open", "heading_open"):
            node = toks[i + 1]
            tk, only = _inline(node)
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
                    tk = tk[k:]
                kind = ("item", lists[-1][:-5] if lists else "", box, quote, depth)
            else:
                kind = ("para", "", "", quote, depth)
            first = False
            out.append({"kind": kind, "map": list(t.map), "tokens": tk, "only": only})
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
            tk = []
            for m in WORD.finditer(plain):
                x = " " if m.group(0).isspace() else m.group(0)
                if not (x == " " and tk and tk[-1][0] == " "):
                    tk.append((x, NONE, None))
            out.append({"kind": ("html", "", "", quote, depth), "map": list(t.map), "tokens": tk, "only": [t.content]})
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
# paragraph FOOTER_LABEL, then a `*` bullet list of three items: the time of the last sync that wrote that side, the
# file's path from the repository root as a code span, the Doc's link. The label keeps the list apart from a list
# that ends the body. Stripped from both sides before they are compared or merged, written after; `--no-footer` on a
# writing command turns it off, and the state file remembers.

FOOTER_MARK = "md2gdoc sync last change: "
FOOTER_LABEL = "Read-only Footer For Sync"
_LIST_START = re.compile(r"^ {0,3}(?:[-*+]|\d{1,9}[.)])[ \t]")
_BULLET = re.compile(r"^[-*+][ \t]+")


_FOOTER_LABEL_LINE = re.compile(r"^([*_]{0,3})" + re.escape(FOOTER_LABEL) + r"[*_]{0,3}[ \t]*$")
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
    """Where the tool's footer stands (PD-005, R8), as (the label's line, the line after its third item, the three
    items' texts), or None. The footer is the label on a line of its own and three bullet items under it, the first
    opening with the mark. It is the tool's in two cases only. Its link is this Doc's own (`own`, the Doc's id):
    then wherever it stands, whatever follows it and whatever else the label's line holds, the last such. Or it is
    a paragraph and a list at the margin, outside code and outside an HTML comment (`_code_lines`), the third item
    holding a link, and nothing follows it but list items, the first of them right under its list (a task line a
    tool appended), and the lines of an image's data the export ends with: again the last such. Any other text of
    that shape is the file's own: three bare lines as before PT-047, a heading for a label, a copy with another
    Doc's link in the middle of the file, one inside a fenced block (CB-510, FT-003, FT-564)."""
    kept = [i for i, line in enumerate(lines) if line.strip()]
    found = None
    if own:
        link = re.compile(r"/d/" + re.escape(own) + r"(?![\w-])")
        for n, k in enumerate(kept):
            three = [i for i in kept[n + 1:n + 4] if i <= k + 7]
            marks = [_BULLET.match(lines[i]) for i in three]
            if FOOTER_LABEL in lines[k] and len(three) == 3 and all(marks):
                texts = [lines[i][m.end():].rstrip() for i, m in zip(three, marks)]
                if texts[0].startswith(FOOTER_MARK.rstrip()) and link.search(texts[2].replace("\\", "")):
                    found = (k, three[2] + 1, texts)
        if found:
            return found
    code = _code_lines(lines)
    for n, k in enumerate(kept):
        three = kept[n + 1:n + 4]
        if (len(three) < 3 or not _FOOTER_LABEL_LINE.match(lines[k]) or (k and lines[k - 1].strip())
                or not code.isdisjoint([k, *three])):
            continue
        marks = [None if _RULE_LINE.match(lines[i]) else _FOOTER_ITEM.match(lines[i]) for i in three]
        if not all(marks):
            continue
        texts = [lines[i][m.end():].rstrip() for i, m in zip(three, marks)]
        rest = [i for i in kept[n + 4:] if not _DEFINITION.match(lines[i])]  # no paragraph: an image's data
        under = not rest or (rest[0] == three[2] + 1 and all(
            _ANY_ITEM.match(lines[i]) and not _RULE_LINE.match(lines[i]) and i not in code for i in rest))
        if texts[0].startswith(FOOTER_MARK.rstrip()) and "http" in texts[2] and under:
            found = (k, three[2] + 1, texts)
    return found


def split_footer(text: str, own: str | None = None) -> tuple[str, list[str] | None]:
    """The text without its footer, and the footer's three lines, or None when the text holds no footer. Which
    lines are the footer is `_footer_at`'s rule, `own` the id of the Doc the text is synced with, where there is
    one; lines appended after the footer (a task line `chadkit task add` wrote) stay body, so the next write
    moves the footer back to the end.
    The blank before the footer was the footer's own: when a list item is appended right after a list, it goes with
    the footer, since a blank there makes the Doc's list loose (PT-036/syncs.out.txt); elsewhere it stays, a
    paragraph followed by a list or a paragraph wanting one."""
    lines = text.rstrip("\n").split("\n")
    at = _footer_at(lines, own)
    if at is None:
        return text, None
    start, end, footer = at
    before, after = lines[:start], lines[end:]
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
    if footer is None:
        return body
    items = "".join(f"* {line}\n" for line in footer)  # `*`, as the edit path's fresh bullet exports
    return (body + "\n" if body.strip() else "") + FOOTER_LABEL + "\n\n" + items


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


def footer_wanted(args, state: dict, md: Path | None = None) -> bool:
    """Whether this file carries the footer: off once `--no-footer` was given, which the state file remembers, from
    that command on even when it writes nothing else."""
    if getattr(args, "no_footer", False) and state.get("footer", True):
        state["footer"] = False
        if md is not None and state_path(md).exists():
            save_state(md, state)
    return state.get("footer", True)


def edits_only(args, state: dict, md: Path) -> bool:
    """Whether this file's Doc is written by edits alone, a whole replace refused: on once `--edits-only` was given,
    which the state file remembers; `--replace` lifts it for one run (PT-052)."""
    if getattr(args, "edits_only", False) and not state.get("edits_only"):
        state["edits_only"] = True
        if state_path(md).exists() and not args.dry_run:
            save_state(md, state)
    return bool(state.get("edits_only")) and not getattr(args, "replace", False)


def footer_for(want: bool, *present: list[str] | None, md: Path, link: str, fresh: bool) -> list[str] | None:
    """The footer a side gets: none when off; new when a body was written (`fresh`); else the footer a side already
    has, so an in-sync run adds a missing footer without changing the other side's time."""
    if not want:
        return None
    if not fresh:
        for footer in present:
            if footer is not None:
                return footer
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
    """(start, end, text) per body paragraph, the text as wide as the indexes: an element that is not a text run
    (an image, a rule, a footnote mark) stands in as one placeholder per index it takes."""
    out = []
    for el in body["content"]:
        if "paragraph" in el:
            text = "".join(e["textRun"]["content"] if "textRun" in e else "\ufffc" * (e["endIndex"] - e["startIndex"])
                           for e in el["paragraph"]["elements"])
            out.append((el["startIndex"], el["endIndex"], text))
    return out


def anchored_comments(resp: dict) -> list[dict]:
    """The open comments of a `documents.get` with comments: author, content, replies, the anchored text, the plain
    text of the paragraph it starts in and its offset there, so a carry-over can find the place again."""
    tab = resp["tabs"][0]["documentTab"]
    anchors = tab.get("commentAnchors", {})
    paras = _body(tab["body"])
    out = []
    for c in resp.get("comments", []):
        if c.get("status", "OPEN") != "OPEN":
            continue
        a = anchors.get(c.get("anchorId", ""))
        r = a["ranges"][0] if a and a.get("ranges") else None
        para = next(((s, t) for s, e, t in paras if r and s <= r["startIndex"] < e), None)
        text = offset = None
        if r and para:
            offset = r["startIndex"] - para[0]
            text = "".join(t for _, _, t in paras)[r["startIndex"] - paras[0][0]:r["endIndex"] - paras[0][0]]
        out.append({"id": c["commentId"], "author": c["headPost"]["author"].get("displayName", "?"),
                    "content": c["headPost"]["content"], "anchored": text,
                    "para": para[1][:-1] if para else None, "offset": offset,
                    "replies": [(p["author"].get("displayName", "?"), p["content"]) for p in c.get("replies", [])]})
    return out


def _place(doc: dict, c: dict) -> tuple[int, int] | None:
    """Where a carried comment goes in the replaced Doc: its text at the same offset of the paragraph that held it,
    else elsewhere in that paragraph, else the one place its text occurs; None when the push changed that text."""
    paras = _body(doc["body"])
    text = c["anchored"]
    if not text:
        return None
    for start, _, plain in paras:
        if plain[:-1] == c["para"]:
            i = c["offset"] if plain.startswith(text, c["offset"]) else plain.find(text)
            if i >= 0:
                return start + i, start + i + len(text)
    body = "".join(t for _, _, t in paras)
    if body.count(text) == 1:
        i = body.index(text)
        return paras[0][0] + i, paras[0][0] + i + len(text)
    return None


def carry_comments(d, doc_id: str, comments: list[dict]) -> dict:
    """After a whole replace: each comment read before it is written again at its text, its replies after it, and
    the orphan deleted; written by the token's user, who names the author. Counts for the output."""
    out = {"carried": 0, "unplaced": [], "undeleted": 0}
    if not comments:
        return out
    doc = d.get_doc(doc_id)
    for c in comments:
        place = _place(doc, c)
        if place is None:
            out["unplaced"].append(c["anchored"] or c["content"][:40])
            continue
        new_id = d.insert_comment(doc_id, place[0], place[1],
                                  f"{c['content']}\n\n(carried over a sync; by {c['author']})")
        for author, content in c["replies"]:
            d.reply(doc_id, new_id, f"{content}\n\n(carried over a sync; by {author})")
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
    if export is not None and d.export(doc_id) != export:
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

HELP = f"""\
Two-way sync between one or more markdown files and one native Google Doc. Either side may add, edit, or tick a
line; `sync` merges both, `push` and `pull` move one way.

commands:
  init FILE      create the Doc from FILE and write the state file; prints the Doc's link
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
  pull FILE      export the Doc, undo the converter's noise, carry the Doc's changes onto FILE, which keeps
                 its own shape and its HTML comments away from the changed lines; refused when FILE changed
                 since the last sync; --force writes the Doc's text as it is, changed or not; refused while
                 the Doc holds a pending suggestion, which
                 the export cannot tell from the text (push, sync and init --doc refuse it too; a dry run of
                 init makes no call)
  push FILE      write FILE's changes to the Doc; refused when the Doc changed since the last sync, or while
                 it holds a pending suggestion, which a whole replace would drop. Changed
                 lines are edited in place through the Docs API, so comments and formatting elsewhere stay;
                 a diff that ticks a box, changes a `-` list's nesting, or changes, adds or removes a table,
                 code, a quote, an image or a rule replaces the whole Doc, and the comments are written
                 again at their text, by you, naming each author; a closed fence at the margin is sent as
                 code lines alone, so its language and its spelling (backticks or tildes, how many) are never
                 a reason to write the Doc: changed alone, nothing is pushed, and FILE keeps them
  sync FILE      merge both sides' changes since the last sync, write FILE, push the Doc; a line changed
                 differently on both sides is written to FILE between <<<<<<< api-edited (FILE's version) and
                 >>>>>>> hand-edited (the Doc's), nothing is pushed, and the exit code is 2; remove the
                 markers, keeping the lines you want, and the next sync sends what FILE holds there to
                 the Doc; marker lines FILE held before that sync, or at the last sync, are its own text and
                 are synced as text; refused while the Doc holds a pending suggestion, like pull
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
  auto FILE --run  what a schedule runs, the unattended run: as sync, the whole replace of the Doc included
                 when a change needs one (an edits-only file refuses it, exit 3: --edits-only below), but it
                 never opens a browser (a token
                 that is missing or that Google refuses is exit 1; any command run by hand logs in again;
                 Google not reached is one more try after 5 seconds, then exit 1 with the token kept), and
                 on a conflict it writes neither FILE nor the Doc, exit 2, until `sync FILE` by hand writes
                 both versions to FILE. After a conflict or a refused token every later run does the same and
                 nothing notifies you: `auto FILE` shows the last run. Each run appends one line to auto.log
                 in the profile's folder, a JSON
                 object of time, file, exit, reason and message
  --no-footer    on init, pull, push, sync: no footer; by default every synced file and its Doc end with the
                 paragraph `Read-only Footer For Sync` and a list of `md2gdoc sync last change: 2026-10-30
                 09:43am PDT` (this machine's clock and
                 zone), FILE's path from the repository root in backticks, and the Doc's link, refreshed by
                 whichever command writes that side and never read as a change (each file of a file group
                 has its own, refreshed when that file is written); remembered in the state file, so one
                 --no-footer is enough. The label and three `*`, `-` or `+` items are read as the footer in two
                 cases only: the link is this Doc's own, wherever they stand; or they are a paragraph and a
                 list at the margin, outside code, with nothing under them but list items put right under
                 the list, as a tool appends a task line. Lines under the footer are FILE's text, and the next
                 write puts the footer back at the end. Any other text of that shape is FILE's own: a copy
                 with another Doc's link above other text, one in a fenced block, a heading for the label,
                 three bare lines
  --edits-only   on push, sync: from now on write this file's Doc by edits alone, so every heading keeps its link
                 (#heading=...) and the Doc its outline, which a whole replace renews; a push whose changes
                 need the whole replace is then refused, exit 3, the Doc untouched (sync has written FILE by
                 then; the next sync tries again), and a dry run says so too; remembered in the state file
                 as `edits_only`. --replace allows the whole replace for one run
  --version      alone, no command: md2gdoc's version, and run from its git checkout, the commit and date
  --dry-run      on any command: say what would happen, change nothing (status: local side only, no network;
                 push and sync: with --json, `write` says edits or replace)
  --json         on any command: one JSON object on stdout and nothing else: command, file, exit, reason (a
                 fixed word: created, attached, pulled, pushed, synced, status, in_sync, nothing_to_push,
                 conflict, markers, refused_doc_changed, refused_file_changed, refused_suggestions,
                 refused_marks, refused_replace, error; from auto: scheduled, schedule, no_schedule,
                 unscheduled, schedules, by_hand), message (the prose), files (a file group's, FILE
                 first), and per
                 command written, pushed, conflicts, version, link, the diffs,
                 suggestions and warnings, write (edits or replace, with requests, or why and the comments
                 carried); for agents (docs/agents.md)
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
  FILE{STATE_SUFFIX}       the state file next to FILE: Doc id, link, Drive version, the normalized snapshot of
                       what the Doc held after the last sync and of what FILE held (the merge base), and
                       `footer: false` after --no-footer, `edits_only: true` after --edits-only; for a file
                       group, `files`, the other files'
                       paths from FILE's folder; commit it, so a clone syncs the same Doc; `rules` numbers the
                       normalizing rules that wrote the two texts: one with a lower number than this md2gdoc's
                       has both normalized again and is rewritten by the next command, status and a refused
                       one too, dry runs aside, which says so when a line came out different; one with a
                       higher number than this md2gdoc knows, written by a newer md2gdoc, is refused, exit 1
  <config>/NAME/       one folder per profile, NAME the account name, holding that profile's {CLIENT_FILE}
                       (the OAuth client, from a Cloud project under that Google account) and {TOKEN_FILE} (the
                       cached token, which remembers the scope); neither is ever in a repository; and
                       once FILE has a schedule, auto.log, one line per unattended run, and auto.out, what
                       launchd caught of a run's own output
  <config>             $MD2GDOC_CONFIG_DIR; else on Windows %APPDATA%\\md2gdoc; else $XDG_CONFIG_HOME/md2gdoc,
                       else ~/.config/md2gdoc

exit codes:
  0  done            1  usage, setup, state file or Google error; auto FILE WHEN on Linux and Windows, where
     nothing is installed, and auto --off and --list there; an install or a removal launchd refused; a read
     of the Doc that did not settle (reading the Doc, above)
  2  conflict: both sides changed one line (sync; auto --run, which then writes neither FILE nor the Doc), or
     FILE, or a file
     of its group, still holds conflict markers (sync, push): more marker lines than it held before the sync
     that marked the conflict
  3  refused: push when the Doc changed since the last sync, pull when FILE did (sync, or pull --force);
     sync when the Doc changed between its export and its push (run it again); pull, push, sync and
     init --doc while the Doc holds a pending suggestion (accept or reject it in the Doc); pull, sync and
     init --doc when a file group's file marks in the Doc are not the ones expected; push and sync of an
     edits-only file when the changes need a whole replace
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
    r"""The file's text with `\n` line endings, whatever the file uses; `write_md` restores CRLF when it had it."""
    if not md.is_file():
        raise SystemExit(f"md2gdoc: {md} is not a file")
    return md.read_text(encoding="utf-8")  # universal newlines: CRLF read as \n


def write_md(md: Path, text: str) -> None:
    """Write the file with the line endings it had: CRLF when a CRLF is in it today, else LF, on every platform."""
    crlf = md.is_file() and b"\r\n" in md.read_bytes()
    md.write_text(text, encoding="utf-8", newline="\r\n" if crlf else "\n")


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
        write_md(path, with_footer(part, footer and [footer[0], f"`{repo_path(path)}`", footer[2]]))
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
                f"{state_path(md).name} held both sides as older rules normalized them (rules {was['from']}, now "
                f"{was['to']}); {'would normalize' if args.dry_run else 'normalized'} them again, {was['lines']} "
                f"line{'s' if was['lines'] > 1 else ''} other than stored, so a line only the rules changed is "
                f"not read as a change"]
    return out


def _finish(args, out: dict, code: int, reason: str, *, lines=(), errors=(), **fields) -> int:
    """Print the result and return the exit code: prose lines (stdout, then stderr), or with `--json` one object
    holding `exit`, `reason`, `message` (the prose joined) and every field a command recorded."""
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
    out = _out(args, md, state)
    if args.doc:
        return _attach(args, out, md, drive, names)
    text = read_group(md, state)
    name = args.name or md.stem
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "created", name=name, lines=[
            f"would create Doc {name!r} from {', '.join(str(path) for path in group_paths(md, state))} "
            f"({len(text.splitlines())} lines) and write {state_path(md)}"])
    d = drive(args.account, args.scope)
    want = footer_wanted(args, state)
    body, _ = split_footer(normalize(text))
    state.update(d.create(name, push_form(doc_view(body)), args.folder))
    left = (f"the Doc was created, {state['link']}, and no state file written; trash that Doc in Drive and run init "
            f"again")
    footer = footer_for(want, md=md, link=state["link"], fresh=True)
    if footer is not None:  # the file gets its footer, and the Doc, which the create could not name, gets it by edits
        _, export, doc = read_doc(args, out, d, state["doc_id"], None, left)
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
    code, export, _ = read_doc(args, out, d, args.doc, "init")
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
    footer = footer_for(want, doc_footer, md=md, link=state["link"], fresh=doc_footer is None)
    # the Doc, a first pull's source, is not written; its first push adds a footer
    write_group(md, with_footer(body, footer), state)
    state.update(snapshot=body, local=body)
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


def read_doc(args, out: dict, d, doc_id: str, verb: str | None, then: str = "nothing was written; run it again"
             ) -> tuple[int | None, str, dict | None]:
    """The settled read every command takes of the Doc (PD-005, R1): the export, `documents.get`, and the export
    again, READ_GAP seconds after the first: so an edit that lands between them moves an export, and the read is
    taken again. The read is settled when the two exports agree byte for byte and pass `shows_code`
    against that `documents.get`; else all three are read again, READ_TRIES times at most. When no try settles and
    every export read agrees with every other, they are taken as the Doc's with a warning; otherwise the command
    ends, exit 1, with `then` saying what it left. Returns (None, the export, the `documents.get`).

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
            return None, first, doc
    if len(set(exports)) > 1:
        raise SystemExit(UNSETTLED.format(len(exports), READ_GAP, then))
    out["warnings"] = [*out.get("warnings", []), TAKEN.format(len(exports))]
    return None, exports[0], doc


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
    local, file_footer = split_footer(normalize(text), state["doc_id"])
    want = footer_wanted(args, state, md)
    out.update(doc_id=state["doc_id"], link=state["link"])
    if local != state["local"] and not args.force and not args.dry_run:
        return _finish(args, out, EXIT_MOVED, "refused_file_changed", errors=[
            f"pull refused: {who(md, state)} changed since the last sync; sync, or pull --force to overwrite it"])
    d = drive(args.account, args.scope)
    code, export, _ = read_doc(args, out, d, state["doc_id"], "pull")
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
    footer = footer_for(want, file_footer, doc_footer, md=md, link=state["link"], fresh=new != local)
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
    code, export, doc = read_doc(args, out, d, state["doc_id"], "push")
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
    footer = footer_for(want, md=md, link=state["link"], fresh=True)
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
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "status", lines=lines)
    d = drive(args.account, args.scope)
    _, export, _ = read_doc(args, out, d, state["doc_id"], None, "nothing is written by status; run it again")
    doc_text = split_footer(export if as_read else doc_form(export, state), state["doc_id"])[0]  # as sync reads it
    version = d.version(state["doc_id"])
    out.update(doc_changed=doc_text != state["snapshot"], version=version, version_at_sync=state["version"])
    lines.append(f"Doc {state['link']}: {'changed' if out['doc_changed'] else 'unchanged'}"
                 f" (version {state['version']} -> {version})")
    return _finish(args, out, EXIT_OK, "status", lines=lines)


def cmd_sync(args, drive) -> int:
    md = Path(args.file)
    state = load_state(md)
    out = _out(args, md, state)
    text = read_group(md, state)
    out.update(doc_id=state["doc_id"], link=state["link"])
    if markers_left(text, state):
        return _finish(args, out, EXIT_CONFLICT, "markers", errors=[
            f"sync refused: {who(md, state)} holds conflict markers from the last sync; resolve them first"])
    if state.get("rules") == RULES_B:
        return sync_b(args, drive, md, state, out, text)
    local, file_footer = split_footer(normalize(text), state["doc_id"])
    if (waits := pending(state)) and _divider_left(local, waits):
        return _finish(args, out, EXIT_CONFLICT, "markers", errors=[
            f"sync refused: {who(md, state)} holds a `=======` line the last sync's markers left; remove it first"])
    want = footer_wanted(args, state, md)
    edits_only(args, state, md)  # remembered from this command on, whatever it goes on to write
    d = drive(args.account, args.scope)
    code, export, doc = read_doc(args, out, d, state["doc_id"], "sync")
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
        if TAKE_OVER and not args.dry_run and not edits_only(args, state, md):  # in sync on both sides (R9)
            take_over(state, text, export)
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
    footer = footer_for(want, file_footer, doc_footer, md=md, link=state["link"],
                        fresh=file_changed or doc_changed or local != held)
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
        how += f", {wrote['carried']} comments carried"
        if wrote["unplaced"]:
            how += f", {len(wrote['unplaced'])} not placed (their text changed)"
    errors = [f"{len(wrote['unplaced'])} comments could not be carried; they stay in the Doc's comment list "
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
        f"merges them; run sync"))
    snapshot, _ = split_footer(normalize(export, body), state["doc_id"])
    state.update(version=d.version(state["doc_id"]), snapshot=snapshot, local=body)
    state.pop(PENDING, None)  # a new base: what a conflict left to resolve was resolved against the old one
    save_state(md, state)
    lost = diff(sent, snapshot, f"{md} (sent)", f"{md} (Doc)")
    came_back = [name for _, name in marks(snapshot)]
    if state.get("files") and came_back != state["files"]:  # behind the join check: a line it did not foresee
        errors = [*errors, f"the Doc came back with other file marks than the group's "
                           f"({_marks_differ(came_back, state['files'])}): a line of a file reads as a file mark once "
                           f"through Google, and the next sync will refuse; reword that line, then push"]
    errors = [*errors] + ([f"the Doc holds a different text; `pull --force` would write it back (docs/features.md "
                           f"lists what the converter loses):\n{lost}"] if lost else [])
    return _finish(args, out, EXIT_OK, verb, pushed=True, doc_id=state["doc_id"], link=state["link"],
                   version=state["version"], converter_diff=lost, **fields,
                   lines=[f"{verb} {state['link']}" + (f" by {how}" if how else "")], errors=errors)


# ---- Release B's commands on a state of rules 2 (PD-005). The state file holds the file's body as the command read
# or wrote it, `local`, and the Doc's body as a settled read gave it, `snapshot`, the footer cut off each by R8's rule
# and nothing else computed (R2). The file changed if and only if its body differs from `local`, the Doc if and only
# if its body differs from `snapshot`: the two sides are never compared with each other, so a sync that changed
# nothing writes nothing and says so. A Doc's change is carried into the file's own lines by `carry_checked` (R5); a
# stretch it stops is written as one conflict, the rest carried; when both sides changed, the carried text and the
# file are merged by `merge3`, as release A merges them (R7). A file's change is written to the Doc by `push_b`, the
# one function R6's writer, not built yet, takes the place of: until then it is release A's write path. A state of
# rules 1 is synced by release A's paths, frozen; `take_over` makes it one of rules 2 only where TAKE_OVER is on,
# which it is not until the writer is built, so today only a test makes a state of rules 2.
#
# A conflict, a stretch the carry stopped or a place both sides changed, is answered in the file as with release A
# (PD-004): `pending` holds the Doc's text in the file's lines, each marked place with the Doc's side, as the base
# the next sync compares the file with, so the Doc's side kept is no change, and the file's side kept or a third
# text written is a change that goes to the Doc. `steps` let a file put back to what it was before the conflict take
# the Doc's changes that merged without one (`_steps_b`).

def take_over(state: dict, text: str, export: str) -> None:
    """A state of rules 1 made one of rules 2 (PD-005, R9), at a sync of release A's paths that found both sides in
    sync: its two texts become the file and the Doc as that sync read them, the footer cut off. Called only where
    TAKE_OVER is on. R9's announced whole replace from the file as written is the writer's, which this release does
    not have: the Doc keeps what release A's paths wrote, code as code runs, on which the carry stops or conflicts
    where release A carries, which is why TAKE_OVER is off."""
    state.update(rules=RULES_B, local=split_footer(text, state["doc_id"])[0],
                 snapshot=split_footer(export, state["doc_id"])[0])
    state.pop(PENDING, None)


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


def _steps_b(steps: list, base: str, local: str, merged: str) -> list:
    """`_steps` for a state of rules 2, from the text the command wrote, `merged`, and not from a merge again: the
    file's side of each marked place is what that text holds above `=======`, a stopped stretch's included, which a
    merge of `base`, `local` and the Doc's text cannot know, since only the carry stopped it. So a file whose marked
    places keep the file's side is a change of the file there, which the next sync sends to the Doc (PD-005, R5),
    and not a file restored to before the conflict, which takes the Doc's changes again."""
    kept, answered = file_answered(merged), doc_answered(merged)
    gone = set(base.split("\n")) - set(answered.split("\n")) - {""}
    steps = [[was, _without(was, put_back(local, kept, older), gone)] for was, older in steps]
    most = collections.Counter(local.split("\n")) | collections.Counter(answered.split("\n"))
    twice = any(line and n > most[line] for line, n in collections.Counter(kept.split("\n")).items())
    return steps if twice or put_back(local, kept, answered) != answered else steps + [[local, kept]]


def _with_stops(base: str, local: str, stop: Conflict) -> tuple[str, int]:
    """The merge of a file changed since `base` with a Doc's change the carry stopped in part: the file's change
    merged with the stretches carried (`stop.partial`) by `merge3`, then each stopped stretch's conflict put back
    around the lines the merge left there, the file's own lines now, and the Doc's side as the carry wrote it. So
    a file change inside a stopped stretch stands above its `=======`, never as a conflict inside a conflict."""
    merged, conflicts = merge3(base, local, stop.partial)
    p, m = stop.partial.split("\n"), stop.marked.split("\n")
    ops = matcher(p, m).get_opcodes()
    if any(tag != "equal" and tag != "insert" for tag, *_ in ops):
        return merge3(base, local, stop.marked)  # the marked text is not the carried one with blocks put in
    # Each block: where in `partial` its lines start and end, and its lines before and after them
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
    if opened is not None or rebuilt != m:  # the blocks not found as the carry wrote them: as before, one merge
        return merge3(base, local, stop.marked)
    out = merged.split("\n")
    moves = matcher(p, out).get_opcodes()

    def at(i: int, start: bool) -> int:
        for tag, i1, i2, j1, j2 in moves:
            if (i1 <= i < i2) if start else (i1 < i <= i2):
                return j1 + i - i1 if tag == "equal" else (j1 if start else j2)
        return len(out) if start else 0

    places = [(at(a, True), at(b, False) if b > a else at(a, True), head, tail) for a, b, head, tail in blocks]
    if any(q1 > q2 or (k and q1 < places[k - 1][1]) for k, (q1, q2, _, _) in enumerate(places)):
        return merge3(base, local, stop.marked)
    for (q1, q2, head, tail), (a, b, _, _) in reversed(list(zip(places, blocks))):
        out[q1:q2] = head + out[q1:q2] + _kept_apart(tail, head, p, a, b, out, q1, q2)
    return "\n".join(out), conflicts


def _kept_apart(tail: list[str], head: list[str], p: list[str], a: int, b: int, out: list[str], q1: int,
                q2: int) -> list[str]:
    """A stop's Doc side, `tail`'s lines between `=======` and `>>>>>>>`, with the blank line that parted the
    stretch from its neighbour in the carried text `p` (lines a to b) put back at its end where the merge's text
    `out` (lines q1 to q2) no longer has one there, as where the file deleted the stretch with a blank line beside
    it: so the Doc's side kept reads as the Doc's text, never joined to the line next to it, whichever side is
    empty. The file's side is the merge's own lines and is right as it stands."""
    end = next(k for k, x in enumerate(tail) if x.startswith(f">>>>>>> {THEIRS}"))
    doc, pre, post = tail[1:end], head[:head.index(f"<<<<<<< {OURS}")], tail[end + 1:]
    if not any(x.strip() for x in doc):
        return tail
    above = pre[-1] if pre else out[q1 - 1] if q1 > 0 else None
    below = post[0] if post else out[q2] if q2 < len(out) else None
    if a > 0 and p[a - 1] == "" and above and doc[0]:
        doc = [""] + doc
    if b < len(p) and p[b] == "" and below and doc[-1]:
        doc = doc + [""]
    return tail[:1] + doc + tail[end:]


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
    its own. Lines with no blank line between them, list items, stay as they are."""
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
        for x in sides:
            while x and x[0] == "":
                del x[0]
            while x and x[-1] == "":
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
    """The one stop that is whole (PD-005, R5): the Doc's body emptied of words; nothing written."""
    return _finish(args, out, EXIT_MOVED, "refused_doc_emptied", written=False, pushed=False, errors=[
        f"{verb} refused: {cause}, since the last sync, which is not carried into {md} line by line; `md2gdoc pull "
        f"--force {md}` writes the Doc's text into the file; nothing written"])


def _conflict_b(args, out: dict, md: Path, state: dict, text: str, local: str, merged: str, answered: str,
                theirs: str, base: str, steps: list, footer, conflicts: int, causes: list[str], verb: str) -> int:
    """A sync or pull of rules 2 that ends in a conflict: the file written with its markers, `pending` as PD-004 has
    it, its `local` the Doc's text in the file's lines (`answered`), exit 2. An unattended run writes neither side."""
    merged = _apart(_flat(merged))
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
        state[PENDING] = {"local": answered, "snapshot": theirs, "base": _base_id(state),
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
    own lines; both changes merged; the file's change written to the Doc by `push_b`."""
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
    footer_ok = (file_footer is None) == (not want)  # the Doc's footer moves with its next write for a change
    if not file_changed and not doc_changed and footer_ok and local == held:
        if waits and not args.dry_run:  # every marked place holds the Doc's version: resolved, nothing to write
            state.update(version=version, snapshot=snapshot, local=base)
            del state[PENDING]
            save_state(md, state)
        return _finish(args, out, EXIT_OK, "in_sync", written=False, pushed=False,
                       lines=[f"in sync: neither {who(md, state)} nor the Doc changed since the last sync"])
    stop, carried = None, base
    if doc_changed:
        try:
            carried = carry_checked(base, snapshot, theirs)[0]
        except Conflict as c:
            if c.marked is None:
                return _whole_b(args, out, md, "sync", c.cause)
            stop, carried = c, c.marked
    # The Doc's text in the file's lines: the carried text, and where a stretch stopped, the Doc's side of it
    answered = doc_answered(carried) if stop is not None else carried
    if not file_changed:
        merged, conflicts = carried, 0
    elif not doc_changed:
        merged, conflicts = local, 0
    elif stop is not None:
        merged, conflicts = _with_stops(base, local, stop)
    else:
        merged, conflicts = merge3(base, local, carried)
    if (code := split_held(args, out, md, state, merged, "sync")) is not None:
        return code
    footer = footer_for(want, file_footer, doc_footer, md=md, link=state["link"],
                        fresh=file_changed or doc_changed or local != held)
    if conflicts or stop is not None:
        causes = [x[4] for x in stop.stops] if stop is not None else []
        return _conflict_b(args, out, md, state, text, local, merged, answered, theirs, base, steps, footer,
                           conflicts + (stop.stretches[0] if stop is not None else 0), causes, "sync")
    if args.dry_run:
        diff_file = diff(with_footer(held, file_footer), with_footer(merged, footer), f"{md} (local)",
                         f"{md} (merged)")
        how, diff_doc = {}, ""
        if file_changed:
            doc_now, doc_text = plan_push_b(state, export, carried, merged, footer)
            if doc_text is not None:
                diff_doc = diff(doc_now, doc_text, f"{md} (Doc)", f"{md} (merged)")
                how = would_write(d, doc_id, doc_now, doc_text, doc)
                if how.get("write") == "replace" and edits_only(args, state, md):
                    return _refused(args, out, md, "sync", how["why"], written=False, diff_file=diff_file,
                                    diff_doc=diff_doc)
        return _finish(args, out, EXIT_OK, "synced", written=False, pushed=False, diff_file=diff_file,
                       diff_doc=diff_doc, **how, lines=[diff_file or f"{md} would not change",
                                                     diff_doc or "the Doc would not change"])
    if (code := _moved_b(args, out, md, state, text, "sync")) is not None:
        return code
    file_text = with_footer(merged, footer)
    out["written"] = file_text != text and write_group(md, file_text, state)
    merged = _read_back(md, state, out["written"], file_text)
    if not file_changed:
        state.update(version=version, snapshot=theirs, local=merged)
        state.pop(PENDING, None)
        save_state(md, state)
        return _finish(args, out, EXIT_OK, "synced", pushed=False, version=version,
                       lines=[f"synced {state['link']}: pulled, nothing to push"])
    return push_b(args, out, md, state, d, export, doc, carried, merged, footer, "synced",
                  f"synced {state['link']}: pulled, nothing to push")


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
    if theirs != snapshot:
        try:
            carried = carry_checked(base, snapshot, theirs)[0]
        except Conflict as c:
            if c.marked is None and not args.force:
                return _whole_b(args, out, md, "pull", c.cause)
            if c.marked is None:
                carried, whole = theirs, True
            elif args.force:
                carried = doc_answered(c.marked)  # the Doc's side of each stopped stretch
            else:
                footer = footer_for(want, file_footer, doc_footer, md=md, link=state["link"], fresh=True)
                return _conflict_b(args, out, md, state, text, mine, c.marked, doc_answered(c.marked), theirs,
                                   base, steps, footer, c.stretches[0], [x[4] for x in c.stops], "pull")
    # With --force, the file's own change merged with the Doc's, the Doc's side where both changed one place
    new = merge3(base, mine, carried, THEIRS)[0] if args.force and changed and not whole else carried
    if (code := split_held(args, out, md, state, new, "pull")) is not None:
        return code
    footer = footer_for(want, file_footer, doc_footer, md=md, link=state["link"], fresh=new != local)
    new_text = with_footer(new, footer)
    changes = diff(text, new_text, f"{md} (local)", f"{md} (Doc)")
    if args.dry_run:
        return _finish(args, out, EXIT_OK, "pulled", diff=changes, written=False,
                       lines=[changes or f"{who(md, state)} already matches the Doc"])
    if (code := _moved_b(args, out, md, state, text, "pull")) is not None:
        return code
    written = new_text != text and write_group(md, new_text, state)
    state.update(version=d.version(doc_id), snapshot=theirs,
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
        doc_now, doc_text = plan_push_b(state, export, state["local"], local, footer)
        how = would_write(d, doc_id, doc_now, doc_text, doc) if doc_text is not None else {}
        if how.get("write") == "replace" and edits_only(args, state, md):
            return _refused(args, out, md, "push", how["why"], diff=changes)
        return _finish(args, out, EXIT_OK, "pushed", pushed=False, diff=changes, **how, lines=[changes])
    return push_b(args, out, md, state, d, export, doc, state["local"], local, footer, "pushed",
                  f"nothing to push: the Doc already holds {who(md, state)}'s text; what changed is what a Doc "
                  f"cannot hold, a fence's language or spelling")


def plan_push_b(state: dict, export: str, before: str, after: str, footer) -> tuple[str, str | None]:
    """What release A's write path writes for a file's change from `before`, the file's body the Doc now shows, to
    `after`: the Doc's export normalized with `after`'s fences, footer and all, and the text to write in its place,
    or None where the change is none a Doc shows (release A's `doc_holds`) or the Doc shows it already."""
    doc_now = normalize(export, after)
    shown = split_footer(doc_now, state["doc_id"])[0]
    old, new = normalize(before), normalize(after)
    new_doc = replay(doc_view(old), doc_view(new), shown)
    if new_doc == shown or doc_holds(doc_view(new)) == doc_holds(doc_view(old)):
        return doc_now, None
    return doc_now, with_footer(new_doc, footer)


class _Replies:
    """A Drive that keeps the last reply of a `batchUpdate` the write path sent itself, whose revision id the read
    after the write is held against (PD-005, R2)."""

    def __init__(self, d):
        self.d, self.reply = d, None

    def __getattr__(self, name: str):
        return getattr(self.d, name)

    def batch_update(self, *a, **k):
        self.reply = self.d.batch_update(*a, **k)
        return self.reply


def push_b(args, out: dict, md: Path, state: dict, d, export: str, doc: dict | None, before: str, after: str,
           footer, verb: str, quiet: str) -> int:
    """The file's change from `before` to `after` written to the Doc on a state of rules 2, then the state stored.
    This is the one function R6's writer (PD-005) takes the place of: until it is built, the change is written by
    release A's write path, `plan_push_b` and `write_doc`, edits where its plan allows and else the whole replace,
    as release A writes it. The state then holds `after` and the settled read after the write; where the read's
    revision is not the one the write's reply gave, another writer wrote between, and the state keeps the last
    sync's texts, so the next sync merges (R2). `quiet` is said where nothing the Doc shows changed."""
    doc_id = state["doc_id"]
    doc_now, doc_text = plan_push_b(state, export, before, after, footer)
    if doc_text is None:
        state.update(version=d.version(doc_id), snapshot=split_footer(export, doc_id)[0], local=after)
        state.pop(PENDING, None)
        save_state(md, state)
        return _finish(args, out, EXIT_OK, "nothing_to_push" if verb == "pushed" else verb, pushed=False,
                       version=state["version"], lines=[quiet])
    seen = _Replies(d)
    try:
        wrote = write_doc(seen, doc_id, doc_now, doc_text, with_footer(after, footer), edits_only(args, state, md),
                          doc, export)
    except Refused as e:
        return _refused(args, out, md, verb[:-2], e.args[0])
    except Moved:
        return _finish(args, out, EXIT_MOVED, "refused_doc_changed", pushed=False, errors=[
            f"{verb[:-2]} refused: the Doc changed while writing; run it again"])
    except Exception as e:
        if "revision" not in str(e).lower():
            raise
        return _finish(args, out, EXIT_MOVED, "refused_doc_changed", pushed=False, errors=[
            f"{verb[:-2]} refused: the Doc changed while writing; run it again"])
    how = f"{wrote['requests']} edits" if wrote["write"] == "edits" else f"a whole replace ({wrote['why']})"
    if wrote.get("carried") or wrote.get("unplaced"):
        how += f", {wrote['carried']} comments carried"
        if wrote["unplaced"]:
            how += f", {len(wrote['unplaced'])} not placed (their text changed)"
    errors = [f"{len(wrote['unplaced'])} comments could not be carried; they stay in the Doc's comment list "
              f"without an anchor: {'; '.join(repr(t) for t in wrote['unplaced'])}"] if wrote.get("unplaced") else []
    made = ((seen.reply or {}).get("writeControl") or {}).get("requiredRevisionId") \
        if wrote["write"] == "edits" and isinstance(seen.reply, dict) else None
    _, export, after_doc = read_doc(args, out, d, doc_id, None, (
        f"the Doc was written and {state_path(md).name} was not, so the next sync reads both sides as changed and "
        f"merges them; run sync"))
    if made and after_doc is not None and after_doc.get("revisionId") != made:
        return _finish(args, out, EXIT_OK, verb, pushed=True, state_moved=False, **wrote, lines=[
            f"{verb} {state['link']} by {how}"], errors=[*errors, (
                f"the Doc changed again right after this write, by another writer: {state_path(md).name} keeps the "
                f"last sync's texts, so the next sync merges that change")])
    state.update(version=d.version(doc_id), snapshot=split_footer(export, doc_id)[0], local=after)
    state.pop(PENDING, None)  # a new base: what a conflict left to resolve was resolved against the old one
    save_state(md, state)
    # What the converter made of the text sent, said as release A's `_record` says it
    sent = split_footer(doc_view(with_footer(after, footer)) if wrote["write"] == "replace" else doc_text, doc_id)[0]
    lost = diff(sent, split_footer(normalize(export, after), doc_id)[0], f"{md} (sent)", f"{md} (Doc)")
    came_back = [name for _, name in marks(state["snapshot"])]
    if state.get("files") and came_back != state["files"]:
        errors = [*errors, f"the Doc came back with other file marks than the group's "
                           f"({_marks_differ(came_back, state['files'])}): a line of a file reads as a file mark once "
                           f"through Google, and the next sync will refuse; reword that line, then push"]
    errors = [*errors] + ([f"the Doc holds a different text; `pull --force` would write it back (docs/features.md "
                           f"lists what the converter loses):\n{lost}"] if lost else [])
    return _finish(args, out, EXIT_OK, verb, pushed=True, doc_id=doc_id, link=state["link"],
                   version=state["version"], converter_diff=lost, **wrote,
                   lines=[f"{verb} {state['link']} by {how}"], errors=errors)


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
                           help="write the Doc by edits alone and refuse a whole replace; remembered")
            p.add_argument("--replace", action="store_true",
                           help="allow a whole replace this once, for a file that is edits-only")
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
