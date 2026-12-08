"""A second look at a carried file, by another reader and with no function of the carry: is it wrong?

The reader here is mistune, which turns markdown into HTML; the HTML is walked into one ordered list of entries: a
mark where a block opens (paragraph, heading and level, list item and its box, table row, rule, code), then its
words, each with its styles, its link target and the kind of the block it stands in: the block's tag, how many
quotes and how many lists it is inside, the type of its list, a code block's info string. A code block's lines are
entries byte for byte. Nothing is shared with carry.py or reader.py. Two facts about the texts are said here in
this file's own code, since without them the two readers would not be asked the same question: `[-]` is a box; in
code a U+000B from the Doc is a line break; and a box's state written as text behind a box of an export, `\\[x\\]`
or `\\[-\\]`, is the tool's literal tick only where the file holds that line in that state (`tool_ticks`), and a
person's words anywhere else. One fact about Google is said as a fact about the Doc's side only:
an export shows every heading in bold, so bold in a heading of an export says nothing. The file's side is read as
it is: bold the carry writes into a heading is bold the file gained, and the Doc's change must account for it.

The question is put in order, not in bags: the list of changes from the file to the carried file must be the list
of changes from the Doc's last export to its new one, change for change. It is put on words and block marks, where
each change is held with the word before it and the word after, so its place counts; then, word by word, on what
the change did to the word's styles, to its target and to the kind of its block; and on the targets themselves,
where the carried file may hold a new target only if the Doc's new export holds it as new. Then looks at what no
reading holds: no file-only part is gone while its line's words are still in the Doc, and every line of the file
still in the carried file has the bytes it had.
"""

from __future__ import annotations

import collections
import difflib
import re
from html.parser import HTMLParser

import mistune



class Render(mistune.HTMLRenderer):
    def block_code(self, code, info=None):
        """A code block with its whole info string, where the library keeps the first word alone."""
        return '<pre data-info="%s"><code>%s</code></pre>\n' % (
            mistune.escape((info or "").strip()), mistune.escape(code))


RENDER = mistune.create_markdown(renderer=Render(escape=False), plugins=["strikethrough", "table", "task_lists"])
WORD = re.compile(r"[^\W_]+|[^\w\s]|_")
BLOCKS = ("p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "hr", "pre")
MARKS = {"<%s>" % b for b in BLOCKS} | {"<front matter>", "<img>", "<br>", "<box>", "<box ticked>", "<html>"}
HEADING = re.compile(r"<h[1-6]>")
STYLES = {"strong": "strong", "b": "strong", "em": "em", "i": "em", "del": "s", "s": "s", "code": "code"}
MARK = chr(0xFEFF)
LEAD = re.compile(r">+|[-*+]|#{1,6}|\d+[.)]|\|")
LINE = re.compile(r"(?<=\n)|(?<=\r)(?!\n)")
FRONT = re.compile(r"\A---[ \t]*\n(?:.*\n)*?(?:---|\.\.\.)[ \t]*(?:\n|\Z)")
RESOLVED = re.compile(r"(?m)^([ \t>]*(?:[-*+]|\d+[.)])[ \t]+)\[-\]")
SPELLED = re.compile(r"^([ \t>]*(?:[-*+]|\d+[.)])[ \t]+\[)([ xX-])(\][ \t]+)"  # a task line: its box, then
                     r"(\\?\[([xX-])\\?\](?=[ \t]|$)[ \t]*)?(.*)$")  # a state as text behind it, if any
ONLY = (r"<!--.*?-->", r"</?[a-zA-Z][^>\n]*>", r"\]\([^)\s]*[ \t]+[\"'][^\n]*?[\"']\)",
        r"(?m)^[ \t>]*(?:[-*+]|\d+[.)])[ \t]+\[-\]")


class Walk(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.styles, self.targets, self.out, self.pre = [], [None], [], 0
        self.inside, self.kind = [], ("html", 0, 0, "", "")  # the open quotes and lists; the kind of the open block

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in STYLES:
            self.styles.append(STYLES[tag])
        elif tag == "a":
            self.targets.append(attrs.get("href"))
        elif tag in ("img", "br"):
            self.out.append(("<%s>" % tag, (), None, self.kind))
        elif tag == "input":
            self.out.append(("<box ticked>" if "checked" in attrs else "<box>", (), None, self.kind))
        elif tag in ("blockquote", "ul", "ol"):
            self.inside.append(tag)
        if tag == "pre":
            self.pre += 1
        if tag in BLOCKS:
            self.styles, self.targets = [], [None]  # a tag left open in a line of the file ends with its block
        if tag in BLOCKS and not (tag == "p" and self.out and self.out[-1][0] in ("<li>", "<box>", "<box ticked>")):
            lists = [x for x in self.inside if x != "blockquote"]  # a loose item's own paragraph is the item
            self.kind = (tag, self.inside.count("blockquote"), len(lists), lists[-1] if tag == "li" and lists else "",
                         attrs.get("data-info") or "")
            self.out.append(("<%s>" % tag, (), None, self.kind))

    def handle_endtag(self, tag):
        if STYLES.get(tag) in self.styles:
            self.styles.remove(STYLES[tag])
        if tag == "a" and len(self.targets) > 1:
            self.targets.pop()
        if tag == "pre":
            self.pre -= 1
        if tag in ("blockquote", "ul", "ol") and tag in self.inside:
            self.inside.reverse()
            self.inside.remove(tag)
            self.inside.reverse()
        if tag in BLOCKS + ("blockquote", "ul", "ol"):  # words outside every block are an HTML block's
            self.kind = ("html", self.inside.count("blockquote"), len(self.inside) - self.inside.count("blockquote"),
                         "", "")

    def handle_data(self, data):
        if self.pre:
            data = data.replace("\x0b", "\n")
            data = data[:-1] if data.endswith("\n") else data
            self.out += [(line, ("code line",), None, self.kind) for line in data.split("\n")]
            return
        if self.kind[0] == "html" and data.strip() and (not self.out or self.out[-1][3] != self.kind or
                                                        self.out[-1][0] in BLOCK_MARKS - {"<html>"}):
            self.out.append(("<html>", (), None, self.kind))  # the first words of an HTML block open it
        self.out += [(w, tuple(sorted(set(self.styles))), self.targets[-1], self.kind) for w in WORD.findall(data)]


def reading(text: str, export: bool = False):
    text = text.replace("\r\n", "\n").replace("\r", "\n").removeprefix(MARK)
    front = FRONT.match(text)
    walk = Walk()
    if front:
        kind = ("front matter", 0, 0, "", "")
        walk.out.append(("<front matter>", (), None, kind))
        walk.out += [(line, ("code line",), None, kind) for line in front.group(0).split("\n")]
        text = text[front.end():]
    walk.feed(RENDER(RESOLVED.sub(r"\1[ ]", text)))
    walk.close()
    out = walk.out
    if export:  # Google shows every heading in bold, so in an export bold in a heading says nothing
        out = [(x[0], tuple(y for y in x[1] if y != "strong"), x[2], x[3]) if x[3][0][:1] == "h" and x[3][0] != "hr"
               else x for x in out]
    return notes_last(out)


def notes_last(out):
    """A footnote's text is read at the end, where Google puts it, wherever the file holds it."""
    blocks, k = [], 0
    while k < len(out):
        end = k + 1
        while end < len(out) and out[end][0] not in BLOCK_MARKS:
            end += 1
        blocks.append(out[k:end])
        k = end
    note = [[x[0] for x in b[1:3]] == ["[", "^"] and ":" in [x[0] for x in b[3:8]] for b in blocks]
    return [x for b, n in zip(blocks, note) if not n for x in b] + [x for b, n in zip(blocks, note) if n for x in b]


BLOCK_MARKS = {"<%s>" % b for b in BLOCKS} | {"<front matter>", "<html>"}


def changes(a, b):
    """The ordered changes from one list of words and marks to another, each as (word before, old, new, word
    after, place). The words before and after are the nearest entries that are no marks. The place tells this
    change from the same change among repeated text: how often, before it, the word before is followed by the
    same old words, and how often, from it on, the same old words are followed by the word after."""
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        head = [x for x in a[:i1] if x not in MARKS]
        before, after = head[-1:], [x for x in a[i2:] if x not in MARKS][:1]
        old, tail = [x for x in a[i1:i2] if x not in MARKS], [x for x in a[i1:] if x not in MARKS]
        seen, coming = before + old, old + after
        out.append((tuple(before), tuple(a[i1:i2]), tuple(b[j1:j2]), tuple(after),
                    (sum(head[k:k + len(seen)] == seen for k in range(len(head))) if seen else 0,
                     sum(tail[k:k + len(coming)] == coming for k in range(len(tail))) if coming else 0)))
    return out


def pieces(a, b):
    """How two lists of words differ, as a set of (one side's words, the other's)."""
    return {(c[1], c[2]) for c in changes(list(a), list(b))}


def turned(a, b) -> bool:
    """One list is the other turned round, which is the same insertion found from its other end."""
    return len(a) == len(b) and any(a[k:] + a[:k] == b for k in range(len(a)))


def same(doc, mine, standing) -> bool:
    """Is the file's change of words the Doc's? What was there and what is there now must be the same on both
    sides, but for a difference the file already had from the Doc's last export, the very same one; and the
    change must sit right after the same word or right before the same word, at the same place among repeats."""
    for a, b in ((doc[1], mine[1]), (doc[2], mine[2])):
        if a != b and not turned(a, b) and not pieces(a, b) <= standing:
            return False
    return (doc[0] == mine[0] and doc[4][0] == mine[4][0]) or (doc[3] == mine[3] and doc[4][1] == mine[4][1])


def deltas(a, b, did):
    """What the Doc did to each word it wrote, in order: the word, and `did(what it was, what it is)`; for a word
    put in, against a word beside it in its block, or against nothing. So the question is never
    what style, target or kind a word has, which the file may spell its own way, but what the change did to it.
    Each word comes with how many of its name stand before it and after it."""
    out = []
    key = [[x[:2] for x in side] for side in (a, b)]
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, key[0], key[1], autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        names = [[x[0] for x in a[i1:i2]], [x[0] for x in b[j1:j2]]]
        old = {}  # inside a stretch that differs, a word that is there on both sides is the same word
        for i, j, size in difflib.SequenceMatcher(None, names[0], names[1], autojunk=False).get_matching_blocks():
            old.update({j + d: i + d for d in range(size)})
        free = [i for i in range(i2 - i1) if i not in old.values()]
        for at, k in enumerate(k for k in range(j2 - j1) if k not in old):
            if free:  # the other words of the stretch: each replaced an old word that had what it has, if one
                alike = [i for i in free if a[i1 + i][1] == b[j1 + k][1]]
                old[k] = alike[0] if alike else free[min(at, len(free) - 1)]  # else the one at its place
        for k, x in enumerate(b[j1:j2]):
            j = j1 + k
            if k in old:
                was = a[i1 + old[k]][1]
                if was == x[1]:
                    continue
            else:
                was = b[j - 1][1] if j and not x[2] else None
                if did is did_kind and x[2]:  # the first word of its block: against the next, else the one before
                    was = b[j + 1][1] if j + 1 < len(b) and not b[j + 1][2] else b[j - 1][1] if j else None
            if did(was, x[1]) is not None:  # nothing done to it is no entry
                out.append((x[0], did(was, x[1]), sum(y[0] == x[0] for y in b[:j]),
                            sum(y[0] == x[0] for y in b[j + 1:])))
    return out


def same_deltas(doc, mine) -> bool:
    """The same words with the same change, each the same one of its name counted from the start of the text or
    from its end: a difference the file already had shifts one count, a wrong place shifts both."""
    return len(doc) == len(mine) and all(d[:2] == m[:2] and (d[2] == m[2] or d[3] == m[3])
                                         for d, m in zip(doc, mine))


def with_blocks(entries, attr):
    """The words of a reading as (word, what `attr` gives for it, is it the first word of its block)."""
    out, first = [], True
    for x in entries:
        if x[0] in BLOCK_MARKS:
            first = True
        elif x[0] not in MARKS:
            out.append((x[0], attr(x), first))
            first = False
    return out


def did_styles(was, now):
    return (frozenset(was or ()) ^ frozenset(now)) - {"code line"} or None  # being code is the block's kind


def did_target(was, now):
    """The target the word took, if it took another, and whether it had one that it lost."""
    return (now if now != was else None, was is not None and was != now) if was != now else None


def did_kind(was, now):
    """What changed of the word's block: another tag, list type or info string as it now is, a depth as a step."""
    if was is None:
        return now
    return tuple((y - x if isinstance(x, int) else y) if x != y else None for x, y in zip(was, now)) \
        if was != now else None


def agrees(delta, doc, mine, held) -> bool:
    """The word of this change stands, in the carried file, in a block that is, in what changed of its kind,
    what it is in the Doc's new export: where the file's nesting differed from the Doc's and no longer does, the
    file is not wrong."""
    word, changed, before, _ = delta
    kinds = [[x[1] for x in side if x[0] == word] for side in (doc, mine)]
    if before >= len(kinds[0]) or before >= len(kinds[1]):
        return False
    if changed[4] is not None and kinds[1][before][4] not in held:
        return False  # an info string is the file's own: the carried file may hold only one the file held
    return all(a == b for a, b, c in zip(kinds[0][before][:4], kinds[1][before][:4], changed) if c is not None)


def plain(entries):
    return [x for x in entries if x[0] not in MARKS]


ATTRS = (("styles", lambda x: frozenset(x[1]), did_styles),
         ("targets, word by word", lambda x: x[2], did_target),
         ("kinds: quote depth, list type and depth, level, info string", lambda x: x[3], did_kind))


def wrong(file_text: str, last: str, new: str, carried: str):
    """The reasons the carried file is wrong; none when it is right."""
    out = []
    last, new = tool_ticks(file_text, last, new)
    f, s, n, c = reading(file_text), reading(last, True), reading(new, True), reading(carried)
    words = [[x[0] for x in t] for t in (f, s, n, c)]
    doc, mine = changes(words[1], words[2]), changes(words[0], words[3])
    standing = pieces(words[1], words[0])
    if len(doc) != len(mine) or not all(same(d, m, standing) for d, m in zip(doc, mine)):
        out.append("words and blocks: the file's change is not the Doc's change")
    heading = sum([x for x in d[1] if x not in MARKS] == [x for x in d[2] if x not in MARKS] for d in doc)
    asked = sum(re.findall(r"[^\W_]+", " ".join(x for x in d[1] if x not in MARKS)) ==
                re.findall(r"[^\W_]+", " ".join(x for x in d[2] if x not in MARKS)) for d in doc)
    names = [[x[0] for x in plain(t)] for t in (s, n)]
    moved = set()  # the blocks of the new export whose words stood in a block of another kind
    for i, j, size in difflib.SequenceMatcher(None, names[0], names[1], autojunk=False).get_matching_blocks():
        moved |= {id(y[3]) for x, y in zip(plain(s)[i:i + size], plain(n)[j:j + size]) if x[3] != y[3]}
    asked += len(moved)
    for name, attr, did in ATTRS:
        sides = [with_blocks(t, attr) for t in (s, n, f, c)]
        doc, mine = deltas(sides[0], sides[1], did), deltas(sides[2], sides[3], did)
        asked += len(doc)
        if did is did_kind and not same_deltas(doc, mine):
            held = {x[3][4] for x in f}
            doc, mine = ([x for x in side if not agrees(x, sides[1], sides[3], held)] for side in (doc, mine))
        if not same_deltas(doc, mine):
            out.append("%s: the file's change is not the Doc's change" % name)
    targets = [{x[2] for x in t if x[2] is not None} for t in (f, s, n, c)]
    if targets[3] - targets[0] != targets[2] - targets[1] or \
            len(targets[0] - targets[3]) > len(targets[1] - targets[2]):
        out.append("link targets: the file's change is not the Doc's change")
    lost = collections.Counter(infos(file_text)) - collections.Counter(infos(carried))
    blocks = [sum(x[0] == "<pre>" for x in t) for t in (s, n)]
    if sum(lost.values()) > max(blocks[0] - blocks[1], 0) and \
            collections.Counter(x[3][4] for x in s if x[0] == "<pre>") == \
            collections.Counter(x[3][4] for x in n if x[0] == "<pre>"):
        out.append("info strings: more are gone from the file than the Doc lost code blocks")
    setext = re.compile(r"(?m)^([^\n#>\-=\s][^\n]*)\n[ \t>]*=+[ \t]*$")
    kept = [re.findall(r"[^\W_]+", x) for x in carried.replace("\r", "").split("\n")]
    under = sum(re.findall(r"[^\W_]+", m.group(1)) in kept for m in setext.finditer(file_text.replace("\r", ""))) - \
        sum(1 for m in setext.finditer(carried.replace("\r", "")))
    heads = [collections.Counter(x for x in t if HEADING.fullmatch(x)) for t in (words[1], words[2])]
    if under > sum((heads[0] - heads[1]).values()) + heading:
        out.append("form: a heading whose words stand lost its underline, and the Doc changed no such heading")
    for mark, name in ((r"\[\^", "a footnote mark"), (r"!\[", "an image")):
        if len(re.findall(mark, carried)) > len(re.findall(mark, file_text)):
            out.append("gained: the carried file holds %s the file did not, which no carry can write" % name)
    said = [len(RESOLVED.findall(t)) for t in (last, new)]  # only a literal the tool wrote reads so in an export
    asked += abs(said[0] - said[1])  # a `[-]` the Doc shows as text, put in or taken out, is a change of form here
    out += boxes_kept(last, new, carried)
    return out + only_kept(file_text, carried, n, max(said[0] - said[1], 0)) + bytes_kept(file_text, carried) + \
        frames_kept(file_text, carried) + spaces_kept(file_text, carried, new) + form_kept(file_text, carried, asked)


def _state(m) -> str:
    return "ticked" if m.group(2) in "xX" else "resolved" if m.group(2) == "-" else "open"


def tool_ticks(file_text: str, last: str, new: str):
    """The two exports with the tool's literal ticks written as the boxes they stand for. `\\[x\\]` or `\\[-\\]`
    behind a box of the last export is the tool's only where the file holds a task line with the same letters and
    digits in that state, and no task line that holds such text itself; else it is a person's words and stays.
    The line it became in the new export, the line at its place or the same line elsewhere, is read by what
    changed: the box if the box changed, else the text if the text changed, else the state it had."""
    alnum = re.compile(r"[^\W_]+")
    mine, own = collections.defaultdict(set), set()
    for line in file_text.replace("\r", "").split("\n"):
        m = SPELLED.match(line)
        if m:
            mine[tuple(alnum.findall(m.group(6)))].add(_state(m))
            own |= {tuple(alnum.findall(m.group(6)))} if m.group(4) else set()
    a, b = last.split("\n"), new.split("\n")
    to, lit, bare = {}, {}, [[x.rstrip() for x in t] for t in (a, b)]
    ops = difflib.SequenceMatcher(None, bare[0], bare[1], autojunk=False).get_opcodes()
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            to.update({i1 + k: j1 + k for k in range(i2 - i1)})
    for i, line in enumerate(bare[0]):  # the same line written again elsewhere
        if i not in to and bare[0].count(line) == 1 and bare[1].count(line) == 1 and SPELLED.match(line):
            to[i] = bare[1].index(line)
    for tag, i1, i2, j1, j2 in ops:  # else the line at its place
        if tag == "replace" and i2 - i1 == j2 - j1:
            to.update({i1 + k: j1 + k for k in range(i2 - i1) if i1 + k not in to and j1 + k not in to.values()})
    for i, line in enumerate(a):
        m = SPELLED.match(line)
        if m and m.group(4) and "\\" in m.group(4):
            words = tuple(alnum.findall(m.group(6)))
            state = "ticked" if m.group(2) in "xX" else {"x": "ticked", "-": "resolved"}[m.group(5).lower()]
            if state in mine.get(words, ()) and words not in own:
                lit[i] = (m, state)
    for i, (m, state) in lit.items():
        a[i] = "%s%s%s%s" % (m.group(1), {"ticked": "x", "resolved": "-", "open": " "}[state], m.group(3), m.group(6))
        n = SPELLED.match(b[to[i]]) if i in to else None
        if n and n.group(4):
            if _state(n) != _state(m):
                state = _state(n)
            elif n.group(5).lower() != m.group(5).lower():
                state = {"x": "ticked", "-": "resolved"}[n.group(5).lower()]
            b[to[i]] = "%s%s%s%s" % (n.group(1), {"ticked": "x", "resolved": "-", "open": " "}[state], n.group(3),
                                     n.group(6))
    return "\n".join(a), "\n".join(b)


def box_states(text: str):
    """Each task line's letters and digits with its state, said from the line alone. Lines with the same words
    are left out."""
    out, seen = {}, collections.Counter()
    for line in text.replace("\r", "").split("\n"):
        m = SPELLED.match(line)
        if m:
            words = tuple(re.findall(r"[^\W_]+", (m.group(4) or "") + m.group(6)))
            seen[words] += 1
            out[words] = _state(m)
    return {k: v for k, v in out.items() if seen[k] == 1}


def boxes_kept(last: str, new: str, carried: str):
    """A task line of the carried file has the state the Doc's new export gives the line with the same words:
    ticked where it is ticked there and not where it is not. `[-]`, which an export holds only for a literal the
    tool wrote, is held where the Doc shows it, and gone where the Doc showed it and shows the box open now."""
    was, now, mine = box_states(last), box_states(new), box_states(carried)
    for words, state in now.items():
        if words not in mine:
            continue
        if (state == "ticked") != (mine[words] == "ticked"):
            return ["boxes: a task line is ticked in the file and not in the Doc, or the other way round"]
        if state == "resolved" and mine[words] != "resolved":
            return ["boxes: the Doc shows `[-]` as text on a line the file does not hold as `[-]`"]
        if state == "open" and mine[words] == "resolved" and was.get(words) == "resolved":
            return ["boxes: the Doc took a `[-]` it showed as text away and the file still holds it"]
    return []


def form_kept(file_text: str, carried: str, asked: int):
    """A line written over a line with the same letters and digits in it is a change of form alone: a marker, a
    number, a style, a level. The file may hold no more of those than `asked`, the changes the Doc made that are
    no change of letters and digits, or than the runs of changed lines in which a unit gained a line or lost the
    line right above, since such a unit may be spelled again. So a unit the Doc did not touch keeps its bytes. A
    box's tick counts as a letter no text holds, U+0298: as `x` it would make a box ticked as the text `[x] ` goes
    read as the same letters."""
    def letters(lines):
        return re.findall(r"[^\W_]+", "\n".join(re.sub(r"^[ \t>]*\d+[.)]", "", re.sub(
            r"^([ \t>]*(?:[-*+]|\d+[.)])[ \t]+\[)[xX](?=\][ \t]|\]$)", "\\1\u0298", x)) for x in lines))

    a, b = ([x.rstrip("\r\n") for x in LINE.split(t.removeprefix(MARK)) if x] for t in (file_text, carried))
    count = spelled = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "replace":
            continue
        if letters(a[i1:i2]) == letters(b[j1:j2]):
            count += 1  # one change of form, however many lines
            continue
        old, new = [tuple(letters([x])) for x in a[i1:i2]], [tuple(letters([x])) for x in b[j1:j2]]
        found = []
        for i, j, size in difflib.SequenceMatcher(None, old, new, autojunk=False).get_matching_blocks():
            found += [i + d for d in range(size)
                      if old[i + d] and a[i1 + i + d].rstrip() != b[j1 + j + d].rstrip()]
        count += len(found)
        # a unit that gained a line, or lost the line right above this one, may be spelled again
        spelled += bool(found) and (len(new) > len(old) or len(new) < len(old) and any(
            i and a[i1 + i - 1].strip() and i - 1 not in found and old[i - 1] not in new for i in found))
    return ["form: more lines changed in form alone than the Doc made changes of form"] \
        if count > max(asked, spelled) else []


def spaces_kept(file_text: str, carried: str, new: str):
    """Where lines were written over lines, the spaces and tabs beside a word that stayed are the ones it had: the
    Doc cannot ask for others, since a reading holds no count of spaces. A gap that holds a line break on either
    side is a wrap, and a gap beside a block's marker is its indent: neither is looked at here. And a written
    line holds no gap wider than one space between two words but one the file held or the Doc's new export
    holds between the same two."""
    a, b = ([x.rstrip("\r\n") for x in LINE.split(t.removeprefix(MARK)) if x] for t in (file_text, carried))
    theirs = {x.lstrip(" \t>") for x in new.split("\n")}
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        ends = {x[len(x.rstrip(" \t")):] for x in a[i1:i2]}  # how the file's lines written over ended
        for k in range(j1, j2) if tag != "equal" else ():  # a written line ends in no space of the carry's own
            x = b[k]
            if x != x.rstrip(" \t") and x[len(x.rstrip(" \t")):] not in ends and \
                    x.lstrip(" \t>") not in theirs and not (
                    x.endswith("  ") and not x.endswith("   ") and k + 1 < len(b) and b[k + 1].strip()):
                return ["spaces: a written line ends in a space that is no hard break and that nobody wrote"]
    wide = re.compile(r"(?=(\S+)([ \t]{2,}|\t)(\S+))")
    known = set(wide.findall(file_text)) | set(wide.findall(new))
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal" and any(g not in known and not LEAD.fullmatch(g[0]) for x in b[j1:j2]
                                  for g in wide.findall(x)):
            return ["spaces: a written line holds a wide gap that neither the file nor the Doc holds"]
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "replace":
            continue
        old, new = (re.findall(r"\s+|\S+", "\n".join(x)) for x in (a[i1:i2], b[j1:j2]))
        words = [[k for k, x in enumerate(side) if not x.isspace()] for side in (old, new)]
        names = [[side[k] for k in at] for side, at in zip((old, new), words)]
        for i, j, size in difflib.SequenceMatcher(None, names[0], names[1], autojunk=False).get_matching_blocks():
            for d in range(size):
                x, y = words[0][i + d], words[1][j + d]
                for step in (-1, 1):
                    ok = [0 <= k + 2 * step < len(side) for side, k in ((old, x), (new, y))]
                    if not all(ok) or LEAD.fullmatch(old[x]) or \
                            any(LEAD.fullmatch(side[k + 2 * step]) for side, k in ((old, x), (new, y))):
                        continue
                    gaps = [old[x + step], new[y + step]]
                    if gaps[0] != gaps[1] and "\n" not in gaps[0] + gaps[1]:
                        return ["spaces: beside a word that stayed, a written line has other spaces than the file's"]
    return []


def frames_kept(file_text: str, carried: str):
    """A line written inside a fence the file already had opens with the white space and quote marks that the
    fence's own line and every line the fence already had open with."""
    had = set(file_text.replace("\r\n", "\n").replace("\r", "\n").removeprefix(MARK).split("\n"))
    blocks, inside = [], None
    for line in carried.replace("\r\n", "\n").replace("\r", "\n").removeprefix(MARK).split("\n"):
        m = re.match(r"([ \t>]*)(`{3,}|~{3,})[ \t]*([^`]*)$", line)
        if inside is None:
            if m:
                inside = (m.group(1), m.group(2))
                blocks.append((inside[0], line in had, []))
        elif m and m.group(2)[0] == inside[1][0] and len(m.group(2)) >= len(inside[1]) and not m.group(3).strip():
            inside = None
        else:
            blocks[-1][2].append(line)
    for indent, old, lines in blocks:
        kept = [re.match(r"[ \t>]*", x).group(0) for x in lines if x in had and x.strip()]
        lead = min(kept + [indent], key=len)
        if old and any(x not in had and x.strip() and not x.startswith(lead) for x in lines):
            return ["frames: a code line is written without the indent of its fence's lines"]
    return []


def infos(text: str):
    """The opening line of each fence that has an info string; a fence line inside a longer fence is code."""
    out, inside = [], None
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        m = re.match(r"[ \t>]*(?:(?:[-*+]|\d+[.)])[ \t]+)*(`{3,}|~{3,})[ \t]*(.*)$", line)
        if not m:
            continue
        if inside is None:
            inside = m.group(1)
            if m.group(2).strip() and "`" not in m.group(2):
                out.append(line)
            elif "`" in m.group(2):
                inside = None
        elif m.group(1)[0] == inside[0] and len(m.group(1)) >= len(inside) and not m.group(2).strip():
            inside = None
    return out


def only_kept(file_text: str, carried: str, doc, freed: int = 0):
    """No file-only part (a comment, a tag, a title, a resolved box, an info string) is gone from the file while
    the words of the line it stood on are still in the Doc, in order. `freed` is how many `[-]` the Doc showed as
    text behind an open box and shows no more: so many may go."""
    doc_words = [x[0] for x in plain(doc)]
    doc_words += [w for x in doc if x[1] == ("code line",) for w in WORD.findall(x[0])]
    out = set()
    lines = file_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    fences = [k for k, x in enumerate(lines) if re.match(r"[ \t>]*(?:`{3,}|~{3,})", x)]
    for rx in ONLY + (None,):
        if rx is None:
            had, has = collections.Counter(infos(file_text)), collections.Counter(infos(carried))
        else:
            had = collections.Counter(m.group(0) for m in re.finditer(rx, file_text, flags=re.S))
            has = collections.Counter(m.group(0) for m in re.finditer(rx, carried, flags=re.S))
        for part in had - has:
            at = file_text.replace("\r\n", "\n").replace("\r", "\n").count("\n", 0, file_text.find(part))
            line = lines[at]
            if at in fences:
                later = [k for k in fences if k > at]
                line = "\n".join(lines[at + 1:later[0] if later else len(lines)])
            words = WORD.findall(re.sub(r"<[^>]*>|\[-\]|^[ \t>]*(?:[-*+]|\d+[.)])", "", line))
            if "[-]" in part and freed > 0:
                freed -= 1
                continue
            if "[-]" in part:  # the `-` is its box's state: gone rightly unless the Doc still shows the box open
                doc_words, words = [x[0] for x in doc if x[0] == "<box>" or x[0] not in MARKS], ["<box>"] + words
            n = len(words)
            if n and any(doc_words[k:k + n] == words for k in range(len(doc_words) - n + 1)):
                out.add("file-only: a part is gone and its line's words are still in the Doc")
    return sorted(out)


def bytes_kept(file_text: str, carried: str):
    """Every line of the file that is still in the carried file has the bytes it had, its line end included; a
    byte order mark is where it was; a line the carry wrote ends as most of the file's lines end; the last line
    ends as the file's last line ended."""
    out = set()
    if carried and file_text.startswith(MARK) != carried.startswith(MARK):
        out.add("bytes: the byte order mark")
    a = [x for x in LINE.split(file_text.removeprefix(MARK)) if x]
    b = [x for x in LINE.split(carried.removeprefix(MARK)) if x]
    plain_a, plain_b = [x.rstrip("\r\n") for x in a], [x.rstrip("\r\n") for x in b]
    ends = [x[len(y):] for x, y in zip(a, plain_a) if x != y]
    usual = max(set(ends), key=ends.count) if ends else "\n"
    kept = set()
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, plain_a, plain_b, autojunk=False).get_opcodes():
        if tag != "equal":
            continue
        kept |= set(range(j1, j2))
        for i, j in zip(range(i1, i2), range(j1, j2)):
            if a[i] != b[j] and i < len(a) - 1 and j < len(b) - 1:
                out.add("bytes: a line the Doc did not change has another line end")
    for j, line in enumerate(b[:-1]):
        if j not in kept and line[len(plain_b[j]):] != usual:
            out.add("bytes: a written line does not end as the file's lines end")
    if a and b and a[-1][len(plain_a[-1]):] != b[-1][len(plain_b[-1]):]:
        out.add("bytes: the end of the last line")
    if not a and b and b[-1] == plain_b[-1]:
        out.add("bytes: the end of the last line")  # a file that had no line gets whole lines
    return sorted(out)
