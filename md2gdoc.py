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
The Google client libraries are imported only on the auth path, so the text layer and the tests run
without them.
"""

from __future__ import annotations

import argparse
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
import sys
import time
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
                       higher number, written by a newer md2gdoc, is refused, exit 1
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
    if wrote > RULES:
        raise SystemExit(f"md2gdoc: state file {path} was written by a newer md2gdoc (rules {wrote}; this one has "
                         f"{RULES}), whose text this one would read as changed; update md2gdoc")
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
    state = {**{key: value for key, value in state.items() if key != REFRESHED}, "rules": RULES}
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
    local = split_footer(normalize(text), state["doc_id"])[0]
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
    doc_text = split_footer(doc_form(export, state), state["doc_id"])[0]  # as sync reads it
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
