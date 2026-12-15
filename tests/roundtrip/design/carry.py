"""The design's carry of a Doc's change into the file, and its check, as a model that runs.

Three texts go in: the file, the Doc's last export and the Doc's new export. The Doc's change is measured between the
two exports only. The file's units are paired with the last export's units only to find where a change goes, by
their words alone: never by style, link target or kind, which Google rewrites on its own. The change is then made
in the file's own lines, and the carried file is read again and held against what the change asks for.

The change is a list of steps, one per unit. Steps on units that stand side by side in the Doc, with no unchanged
unit between them, are one *stretch*: which old unit became which new one is sure only from stretch to stretch.
A step that cannot be carried is a *stop*, and it stops its stretch: the other stretches are carried all the
same, and the stopped one is written into the file as one conflict, the file's lines above and the Doc's units
below, between the markers the merge already uses.
"""

from __future__ import annotations

import collections
import difflib
import re

from reader import BREAK, file_only, units

LEAD = re.compile(r"^([ \t>]*)((?:[-*+]|\d+[.)])[ \t]+)?(\[[ xX-]\][ \t]+)?(#{1,6}[ \t]+)?")
SPELLED = re.compile(r"(\[)[ xX-](\][ \t]+)\\\[[xX-]\\\][ \t]*")  # a box and a state as text behind it: a literal tick
STATES = {"x": "ticked", "-": "resolved"}
LETTER = {"ticked": "x", "resolved": "-", "open": " "}
PIECE = re.compile(r"[ \t]*\\?\n[ \t>]*|[ \t]+|[^\W_]+|[\W_]")
UNDERLINE = re.compile(r"[ >\t]*(=+|-+)[ \t]*")
NEAR = 0.6  # the share of words two units must have in common to be paired when their texts differ
TIGHT = ("item", "row")
MODES = ("words", "marks", "unit")  # how a changed unit is written: tried in this order, the check decides


OURS, THEIRS = "api-edited", "hand-edited"  # the merge's names for the file's side and the Doc's
UNCHECKED = "left out with a step it goes with"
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


def marks(lead) -> str:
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
        return pre + fl.group(2) + marks(nl)[len(nl.group(2)):]  # level or box changed: the file's bullet stays
    return pre + marks(nl)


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
    lead = (nl.group(1) if LEAD.match(s["src"][0]).group(1) == pre else pre) + marks(nl)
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
            lines = (lead.group(1) + marks(lead) + written(n["tokens"], (frozenset(), None), lead.group(1),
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
                raise Conflict(*(why or {}).get(k, (UNCHECKED, False)))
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
    text, want, origin = _write(F, flines, put, after, skip, front)
    return (text, want), (F, gone, info, done, chars(N), boxes, stops,
                          (S, N, pairs, origin, of, spans, steps))


def _whole(f, s, n):
    """The file's unit written whole from the Doc's new unit, in the file's frame: where a unit cannot be cut."""
    if {f["kind"][0], n["kind"][0]} & {"code", "row", "html", "rule", "front"}:
        raise Conflict("the Doc changed what kind of block the unit is")
    pre = LEAD.match(f["src"][0]).group(1)
    lead = pre + marks(LEAD.match(n["src"][0]))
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


def _write(F, flines, put, after, skip, front):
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
        return (lead.group(1) + marks(lead) + written(tokens, (frozenset(), None), lead.group(1),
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
            state[6][:] = [x[:4] + ((bad, False) if x[4] == UNCHECKED else x[4:]) for x in state[6]]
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
