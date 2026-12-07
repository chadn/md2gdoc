"""The form a case's record takes on disk (PT-066, plan step 1); tests/roundtrip/README.md, The store, has the rule.

In memory a case's record holds every text and every `documents.get` where it belongs. On disk a value that is there
more than once is kept once and pointed at: in the file's own `store`, or, when two or more case files hold it, in
record/_shared.json. Nothing is dropped: unpack() gives back what pack() took, and dump_record() checks that before
it returns a file's text.

No call to Google here, and nothing of md2gdoc.
"""

from __future__ import annotations

import collections
import copy
import hashlib
import json
import re
from pathlib import Path

OWN, SHARED = "$", "~"  # a pointer is a string: "$1a2b3c" into the file's own store, "~1a2b3c" into the shared one
POINTER = re.compile(r"[$~][0-9a-f]{6,}")
META, CONTENT, CALLS, SAME = "$meta", "$content", "$calls", "$as the first run, with this id shape"
MIN_STORED = 32  # characters of compact JSON from which a repeated value is kept once
KEY_LENGTH = 6  # characters of a value's SHA-256 its key opens with; one more while two values would share a key
SHARED_FILE = "_shared.json"
FORMAT = 2


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def _shift(node, by: int):
    if not by:
        return node
    if isinstance(node, dict):
        return {k: (v + by if k in ("startIndex", "endIndex") and isinstance(v, int) else _shift(v, by))
                for k, v in node.items()}
    if isinstance(node, list):
        return [_shift(v, by) for v in node]
    return node


def _is_call(c) -> bool:
    """A call of a command's traffic in the one shape the recorder writes, which the file keeps as a row."""
    return isinstance(c, dict) and ("result" in c) != ("error" in c) and \
        set(c) - {"_answered_by"} == {"call", "args", "_tries", "error" if "error" in c else "result"}


def _to_stored(node):
    """A value in the form that repeats most, with nothing lost. A `documents.get` has its fields that are not
    structures under `$meta`, since they are the same for every Doc of a case; a body's `content` becomes `$content`,
    each element's indexes counted from the element's own start, so a paragraph an edit only moved is the same
    value before and after; a command's `traffic` becomes `$calls`, one row a call: the call, its input, `result`
    or `error`, the answer, the tries, and what answered in place of the call when something did. A body whose
    elements do not follow each other without a gap, and traffic in any other shape, are left as they are."""
    if isinstance(node, list):
        return [_to_stored(v) for v in node]
    if isinstance(node, str) and POINTER.fullmatch(node):
        raise ValueError(f"the record holds a text that reads as a pointer of the store: {node}")
    if not isinstance(node, dict):
        return node
    if any(key in node for key in (META, CONTENT, CALLS)):
        raise ValueError(f"the record holds a key the store uses: {sorted(node)[:5]}")
    out = {}
    if "documentId" in node and ("body" in node or "tabs" in node):
        out[META] = {k: v for k, v in node.items() if not isinstance(v, (dict, list))}
        node = {k: v for k, v in node.items() if isinstance(v, (dict, list))}
    for key, value in node.items():
        if key == "body" and isinstance(value, dict) and isinstance(value.get("content"), list):
            at, rel = 0, []
            for el in value["content"]:
                if not isinstance(el, dict) or el.get("startIndex", 0) != at or not isinstance(el.get("endIndex"), int):
                    rel = None
                    break
                rel.append(_to_stored(_shift(el, -at)))
                at = el["endIndex"]
            if rel is not None:
                out[key] = {**{k: _to_stored(v) for k, v in value.items() if k != "content"}, CONTENT: rel}
                continue
        if key == "traffic" and isinstance(value, list) and all(_is_call(c) for c in value):
            out[CALLS] = [[c["call"], _to_stored(c["args"]), "error" if "error" in c else "result",
                           _to_stored(c.get("error", c.get("result"))), c["_tries"], c.get("_answered_by", "")]
                          for c in value]
            continue
        out[key] = _to_stored(value)
    return out


def _from_stored(node, memo: dict | None = None):
    """A stored value as the record has it. With `memo`, a dict, a value met again (the same object, as a file's
    pointers give it when they are followed without copying) is turned once, and the result is that one object
    wherever the value stands."""
    if not isinstance(node, (dict, list)):
        return node
    if memo is not None and id(node) in memo:
        return memo[id(node)][1]
    if isinstance(node, list):
        out = [_from_stored(v, memo) for v in node]
    else:
        out = {}
        for key, value in node.items():
            if key == META:
                out.update(value)
            elif key == CONTENT:
                at, content = 0, []
                for el in value:
                    turned = _from_stored(el, memo)
                    if memo is None:
                        el = _shift(turned, at)
                    else:  # the same element at the same place is one object
                        place = (id(turned), at)
                        if place not in memo:
                            memo[place] = (turned, _shift(turned, at))
                        el = memo[place][1]
                    content.append(el)
                    at = el["endIndex"]
                out["content"] = content
            elif key == CALLS:
                out["traffic"] = [{"call": call, "args": _from_stored(args, memo), kind: _from_stored(answer, memo),
                                   "_tries": tries, **({"_answered_by": by} if by else {})}
                                  for call, args, kind, answer, tries, by in value]
            else:
                out[key] = _from_stored(value, memo)
    if memo is not None:
        memo[id(node)] = (node, out)  # the value is held too, so no other takes its id
    return out


def reshaped(node, old: str, new: str, memo: dict | None = None):
    """A value with one document id's mask in place of another's, the form with `\\_` too. With `memo`, a value
    met again as the same object is turned once."""
    if isinstance(node, (dict, list)):
        if memo is not None and id(node) in memo:
            return memo[id(node)][1]
        out = {k: reshaped(v, old, new, memo) for k, v in node.items()} if isinstance(node, dict) else \
            [reshaped(v, old, new, memo) for v in node]
        if memo is not None:
            memo[id(node)] = (node, out)
        return out
    if isinstance(node, str) and old != new:
        marks = ("\x00", "\x01")  # in no recorded text; so one mask's zeros are never taken for the other's
        node = node.replace(old.replace("_", "\\_"), marks[0]).replace(old, marks[1])
        return node.replace(marks[0], new.replace("_", "\\_")).replace(marks[1], new)
    return node


def _footer_runs(rec: dict) -> list:
    part = rec.get("tool_footer")
    runs = part.get("runs", []) if isinstance(part, dict) else []
    return runs if len(runs) == 2 and all(isinstance(r, dict) and "id_shape" in r for r in runs) else []


def _as_first(first, second):
    """`second` with every part of MIN_STORED characters or more that equals the same part of `first` replaced by
    SAME."""
    text = canonical(second)
    if canonical(first) == text:
        return SAME if len(text) >= MIN_STORED else second
    if isinstance(first, dict) and isinstance(second, dict):
        return {k: (_as_first(first[k], v) if k in first else v) for k, v in second.items()}
    if isinstance(first, list) and isinstance(second, list) and len(first) == len(second):
        return [_as_first(x, y) for x, y in zip(first, second)]
    return second


def _whole(first, second, share: bool = False):
    if isinstance(second, str) and second == SAME:
        return first if share else copy.deepcopy(first)
    if isinstance(first, dict) and isinstance(second, dict):
        return {k: (_whole(first[k], v, share) if k in first else v) for k, v in second.items()}
    if isinstance(first, list) and isinstance(second, list) and len(first) == len(second):
        return [_whole(x, y, share) for x, y in zip(first, second)]
    return second


def _second_run_by_shape(rec: dict) -> dict:
    """With the footer on, each part of the second run's observations that is exactly the first run's, with the
    second Doc's mask in place of the first's, is kept as the string SAME: all of `observed` when all of it is."""
    runs = _footer_runs(rec)
    if not runs or any("observed" not in r for r in runs):
        return rec
    if SAME in canonical(rec):
        raise ValueError("the record holds the text the store uses for a part of the second footer run")
    first, second = runs
    as_second = reshaped(first["observed"], first["id_shape"], second["id_shape"])
    kept = {k: (_as_first(as_second, v) if k == "observed" else v) for k, v in second.items()}
    return {**rec, "tool_footer": {**rec["tool_footer"], "runs": [first, kept]}}


def _second_run_whole(rec: dict, share: bool = False) -> dict:
    runs = _footer_runs(rec)
    if runs and "observed" in runs[0] and "observed" in runs[1]:
        as_second = reshaped(runs[0]["observed"], runs[0]["id_shape"], runs[1]["id_shape"], {} if share else None)
        runs[1]["observed"] = _whole(as_second, runs[1]["observed"], share)
    return rec


class _Keys:
    """A key for each value: the first characters of its SHA-256, one more while another value has that key."""

    def __init__(self):
        self.by_text: dict[str, str] = {}
        self.taken: set[str] = set()

    def of(self, text: str) -> str:
        if text not in self.by_text:
            whole = hashlib.sha256(text.encode("ascii")).hexdigest()
            n = KEY_LENGTH
            while whole[:n] in self.taken:
                n += 1
            self.by_text[text] = whole[:n]
            self.taken.add(whole[:n])
        return self.by_text[text]


def _texts():
    """`text_of`, the canonical text of a value, each dict and list put together from the texts of its parts, so
    that a value inside another is written out once and not once for every value around it."""
    texts: dict[int, str] = {}
    keep: list = []  # each value seen, held so that no other value takes its id

    strings: dict[str, str] = {}

    def string(node: str) -> str:
        if node not in strings:
            strings[node] = json.dumps(node, ensure_ascii=True)
        return strings[node]

    def text_of(node) -> str:
        if isinstance(node, str):
            return string(node)
        if not isinstance(node, (dict, list)):
            return json.dumps(node, ensure_ascii=True)
        if id(node) not in texts:
            if isinstance(node, dict):
                text = "{" + ",".join([string(k) + ":" + text_of(node[k]) for k in sorted(node)]) + "}"
            else:
                text = "[" + ",".join([text_of(v) for v in node]) + "]"
            texts[id(node)] = text
            keep.append(node)
        return texts[id(node)]

    return text_of


def _packer(repeated, keys: _Keys, mark: str, store: dict, shared_keys: dict[str, str]):
    """`put`, which gives a value as a file holds it: a pointer into the shared store when the value is there,
    one into `store` when `repeated(text)` says the value is kept once, else the value with its parts so treated."""
    text_of = _texts()

    def put(node):
        if isinstance(node, (dict, list, str)):
            text = text_of(node)
            if len(text) >= MIN_STORED:
                if text in shared_keys:
                    return SHARED + shared_keys[text]
                if repeated(text):
                    key = keys.of(text)
                    if key not in store:
                        store[key] = None
                        store[key] = inner(node)
                    return mark + key
        return inner(node)

    def inner(node):
        if isinstance(node, dict):
            out = {k: put(v) for k, v in node.items()}
            content = out.get(CONTENT)
            if isinstance(content, list) and content and all(isinstance(el, str) and POINTER.fullmatch(el)
                                                             for el in content):
                out[CONTENT] = "[" + " ".join(content) + "]"  # every element a pointer: all, in one string
            return out
        if isinstance(node, list):
            return [put(v) for v in node]
        return node

    return put, inner, text_of


def _tally(body, text_of) -> collections.Counter:
    """How often each value of MIN_STORED characters or more is in `body`; the parts of a value met again are not
    counted again."""
    count: collections.Counter = collections.Counter()

    def walk(node) -> None:
        if isinstance(node, (dict, list, str)):
            text = text_of(node)
            if len(text) >= MIN_STORED:
                count[text] += 1
                if count[text] > 1:
                    return
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(body)
    return count


_KEYS: list = [None, {}]  # the shared store last packed against, and each of its values' text with its key


def _keys_of(shared: dict) -> dict[str, str]:
    """The canonical text of each value of a shared store, pointers followed, with its key. Kept for the store it
    was made from, which a run of the tests packs every case file against."""
    if _KEYS[0] is not shared:
        done: dict = {}
        _KEYS[:] = [shared, {canonical(_from_packed(v, shared, None, done)): k for k, v in shared.items()}]
    return _KEYS[1]


def stored(rec: dict) -> dict:
    """The record in the form that is packed: traffic as rows, the second footer run as the first where it is
    that. `pack` and `build_shared` take it in place of making it, where a caller needs both."""
    return _to_stored(_second_run_by_shape(rec))


def pack(rec: dict, shared: dict | None = None, body: dict | None = None) -> dict:
    """The record as its file holds it: every value of MIN_STORED characters or more that is there more than once
    moved to `store`, a pointer left in its place; a value the shared store holds pointed at there."""
    body = stored(rec) if body is None else body
    shared_keys = _keys_of(shared or {})
    store: dict = {}
    count: collections.Counter = collections.Counter()
    put, inner, text_of = _packer(lambda text: count[text] > 1, _Keys(), OWN, store, shared_keys)
    count.update(_tally(body, text_of))
    out = inner(body)
    out["store"] = dict(sorted(store.items()))
    return out


def _copy(node):
    """A copy of a JSON value, so that no two places of an unpacked record are one object."""
    if isinstance(node, dict):
        return {k: _copy(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_copy(v) for v in node]
    return node


def _from_packed(node, shared: dict | None, own: dict | None = None, done: dict | None = None,
                 share: bool = False):
    """A packed value with every pointer followed, still in the stored form. With `share`, what a pointer names
    is one object wherever it is pointed at, not a copy for each place."""
    done = {} if done is None else done

    def follow(node):
        if isinstance(node, str) and POINTER.fullmatch(node):
            if node not in done:
                done[node] = follow((own if node[0] == OWN else shared)[node[1:]])
            return done[node] if share else _copy(done[node])
        if isinstance(node, dict):
            if isinstance(node.get(CONTENT), str) and node[CONTENT].startswith("["):
                node = {**node, CONTENT: node[CONTENT][1:-1].split(" ")}
            return {k: follow(v) for k, v in node.items()}
        if isinstance(node, list):
            return [follow(v) for v in node]
        return node

    return follow(node)


def unpack(packed: dict, shared: dict | None = None, share: bool = False) -> dict:
    """The record a packed file holds, every pointer followed. With `share`, a value the file keeps once is one
    object in every place the record has it: many times faster and smaller, and for reading only, since a change
    made in one place would show in all. The recorder never asks for it; the tests do."""
    body = _from_packed({k: v for k, v in packed.items() if k != "store"}, shared, packed.get("store", {}),
                        share=share)
    return _second_run_whole(_from_stored(body, {} if share else None), share)


def lines(node, depth: int, limit: int) -> str:
    """JSON with one key or item a line down to `limit` levels, anything deeper or short on one line."""
    flat = json.dumps(node, ensure_ascii=True, separators=(",", ":"))
    if depth >= limit or len(flat) <= 100 or not isinstance(node, (dict, list)) or not node:
        return flat
    pad = " " * (depth + 1)
    if isinstance(node, dict):
        parts = [f"{pad}{json.dumps(k, ensure_ascii=True)}:{lines(v, depth + 1, limit)}" for k, v in node.items()]
        return "{\n" + ",\n".join(parts) + "\n" + " " * depth + "}"
    return "[\n" + ",\n".join(pad + lines(v, depth + 1, limit) for v in node) + "\n" + " " * depth + "]"


def dump_record(rec: dict, shared: dict | None = None) -> str:
    """The file's text: ASCII only, so every odd character is an escape a reader sees."""
    packed = pack(rec, shared)
    if canonical(unpack(packed, shared)) != canonical(rec):
        raise ValueError("the record does not come back from its packed form")
    return lines(packed, 0, 4) + "\n"


_SHARED: dict[Path, tuple[float, dict]] = {}


def shared(folder: Path) -> dict:
    """The shared store of a record folder: empty when the folder has none."""
    path = folder / SHARED_FILE
    if not path.exists():
        return {}
    stamp = path.stat().st_mtime_ns
    if folder not in _SHARED or _SHARED[folder][0] != stamp:
        _SHARED[folder] = (stamp, json.loads(path.read_text(encoding="utf-8"))["store"])
    return _SHARED[folder][1]


def build_shared(records: list[dict], bodies: list[dict] | None = None) -> dict:
    """The shared store for these records: every value of MIN_STORED characters or more that two or more of them
    hold, each kept once, a value inside another pointed at."""
    bodies = [stored(rec) for rec in records] if bodies is None else bodies
    text_of = _texts()
    held: collections.Counter = collections.Counter()
    values: dict[str, object] = {}
    for body in bodies:
        mine = _tally(body, text_of)
        held.update(mine.keys())
        for text in mine:
            values.setdefault(text, None)

    def find(node) -> None:  # one value for each text held by two files or more
        if isinstance(node, (dict, list, str)):
            text = text_of(node)
            if len(text) >= MIN_STORED and held[text] > 1 and values.get(text) is None:
                values[text] = node
        if isinstance(node, dict):
            for value in node.values():
                find(value)
        elif isinstance(node, list):
            for value in node:
                find(value)

    for body in bodies:
        find(body)
    store: dict = {}
    put, inner, _ = _packer(lambda text: held[text] > 1, _Keys(), SHARED, store, {})
    for text in sorted(t for t, n in held.items() if n > 1):
        put(values[text])
    return dict(sorted(store.items()))


def dump_shared(store: dict) -> str:
    return lines({"format": FORMAT, "note": "values two or more case files hold, each kept once; a case file "
                                            "points at one as ~key", "store": store}, 0, 2) + "\n"
