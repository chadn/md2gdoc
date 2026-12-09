"""A stand-in for the design's one reader of markdown: markdown-it-py, CommonMark with tables and strikethrough.

Four readings are the design's own rules and not the library's: `[-]` is a box, resolved; bold in a heading is not
in the reading; the inline tags Google reads as styles are styles; an HTML block is its text. A box whose item
opens with `\\[x\\]` or `\\[-\\]`, as the export gives a literal tick (the pilot's rows 1 and 6), is read as it
stands, those characters words of the item, and marked `said`: nothing in a text tells the tool's literal from a
person's own words, so carry.py decides it from the file and the Doc's last export together.

It reads a text into units. A unit is one leaf block: a paragraph, a heading, a list item's first paragraph, a table
row, a code block, a thematic break, an HTML block, or the front matter. A unit has its kind, its tokens (the reading)
and the lines of the text it was read from. A token is (text, styles, link target). Space and break tokens carry
no style and no target, so two readings that differ only in whether a space is bold are the same reading.

What it gets wrong beside the tool's own reader is listed in results.txt by the simulation.
"""

from __future__ import annotations

import re

from markdown_it import MarkdownIt

MD = MarkdownIt("commonmark").enable("table").enable("strikethrough")
WORD = re.compile(r"[^\W_]+|\s+|[\W_]")
BOX = re.compile(r"^\[([ xX-])\](?:[ \t]+|$)")
SPELLED = re.compile(r"^\\\[([xX-])\\\](?:[ \t]+|$)")  # a box's state as text behind the box: a literal tick
# front matter: `---` with a line of its own text after it. Google's export puts an empty line after every
# block, so an export that starts with a rule never reads as front matter: its front part is never wider than
# what the file's front matter became in the Doc (a rule, then a heading, FM-001 raw)
FRONT = re.compile(r"\A---[ \t]*\n(?![ \t]*(?:\n|\Z))(?:.*\n)*?(?:---|\.\.\.)[ \t]*(?:\n|\Z)")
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
    toks = MD.parse(text)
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
                    lit = SPELLED.match(node.content[m.end():])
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
