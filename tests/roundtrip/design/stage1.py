"""The design's rules that need no carry, measured over the recorded commands of the tool layers.

Each function returns lines for the results file. Nothing here calls Google or md2gdoc: it reads what the record
holds of release 0.1.0's commands and of Google's answers, and asks what each rule would have done with them.
"""

from __future__ import annotations

import collections
import re

from reader import units

LABEL = "Read-only Footer For Sync"
MARK = "md2gdoc sync last change:"
MONO = "Roboto Mono"
BLOCK = ""
TICK = re.compile(r"(?<!\\)`")
FENCED = re.compile(r"^```+.*?^```+[ \t]*$", re.M | re.S)
LAYERS = ("raw", "tool", "tool_footer")


def text(x):
    return x["text"] if isinstance(x, dict) and "text" in x else x


def mono_and_marks(doc):
    """What a `documents.get` holds that an export must show: runs in the code font outside a code block, and
    the marks that open and close a code block."""
    mono = marks = 0

    def walk(content):
        nonlocal mono, marks
        inside = False
        for el in content:
            if "paragraph" in el:
                for e in el["paragraph"]["elements"]:
                    run = e.get("textRun")
                    if not run:
                        continue
                    font = run.get("textStyle", {}).get("weightedFontFamily", {}).get("fontFamily")
                    for part in re.split("(" + BLOCK + ")", run["content"]):
                        if part == BLOCK:
                            marks += 1
                            inside = not inside
                        elif part.strip() and not inside and font == MONO:
                            mono += 1
            elif "table" in el:
                for row in el["table"]["tableRows"]:
                    for cell in row["tableCells"]:
                        walk(cell["content"])

    walk(doc["body"]["content"])
    return mono, marks


def settled(export: str, doc) -> bool:
    """The count a read must pass: the export shows the code the Doc holds."""
    mono, marks = mono_and_marks(doc)
    fences = len(re.findall(r"^(```+)", export, re.M))
    spans = len(TICK.findall(FENCED.sub("", export)))
    return not ((mono and spans == 0) or fences < marks // 2)


PAIRS = (("export_after", "documents.get"), ("export_after_edit", "documents.get_after_edit"),
         ("export", "documents.get"))


def _walk(node, found, trail=()):
    if isinstance(node, dict):
        for a, b in PAIRS:
            if a in node and isinstance(node.get(b), dict) and "body" in node[b] and isinstance(text(node[a]), str):
                found.append((trail, text(node[a]), node[b]))
        for k, v in node.items():
            if k not in ("events", "earlier_events", "traffic"):
                _walk(v, found, trail + (k,))
    elif isinstance(node, list):
        for k, v in enumerate(node):
            _walk(v, found, trail + (k,))


def rule_read(record):
    """A settled read's count, over every stored pair of an export and the `documents.get` read beside it, and
    over every one-off read, each held against the Docs its own layer of its own case stored."""
    kept = dropped = 0
    one = collections.Counter()
    slipped = []
    for cid, c in record.items():
        docs = collections.defaultdict(list)
        for layer in LAYERS:
            found = []
            _walk(c.get(layer, {}), found)
            for trail, export, doc in found:
                docs[layer].append((trail, doc))
                if settled(export, doc):
                    kept += 1
                else:
                    dropped += 1
        for e in c.get("events", []) + c.get("earlier_events", []):
            saw = e.get("saw")
            if e.get("kind") != "transient_read" or not isinstance(saw, dict) or "export" not in saw:
                continue
            mine = [d for t, d in docs.get(e["layer"], []) if e.get("scenario") in t] or \
                [d for t, d in docs.get(e["layer"], []) if "init" in t or "import" in t]
            if not mine:
                one["no Doc stored in its layer"] += 1
            elif any(settled(text(saw["export"]), d) for d in mine):
                one["accepted"] += 1
                slipped.append("%s %s %s" % (cid, e["layer"], e.get("scenario")))
            else:
                one["rejected"] += 1
    return ["settled pairs of an export and its documents.get: %d accepted, %d rejected" % (kept, dropped),
            "one-off reads, each against the Docs of its own layer and scenario: " +
            ", ".join("%d %s" % (n, k) for k, n in sorted(one.items())) +
            ("; accepted: " + ", ".join(slipped[:6]) if slipped else "")]


def _scenarios(record, layer="tool"):
    for cid, c in record.items():
        o = c.get(layer, {}).get("observed") or {}
        for group in ("doc_edits", "file_edits"):
            for eid, e in o.get(group, {}).items():
                if e.get("sync"):
                    yield cid, o, group, eid, e


def rule_sides(record):
    """What comparing each side with its own stored text would have done on the plain tool layer."""
    out = []
    alone = collections.Counter()
    second = collections.Counter()
    same_read = collections.Counter()
    in_sync = collections.Counter()
    for cid, o, group, eid, e in _scenarios(record):
        s, again = e["sync"], e.get("sync_second")
        if group == "file_edits" and "doc_edit" not in e and s.get("exit") == 2:
            reads = [x for x in s.get("traffic", []) if x.get("call") == "export" and "result" in x]
            first = text(reads[0]["result"]) if reads else None
            alone["conflicts after an edit of the file alone"] += 1
            alone["of those, the export read is the export after init"] += first == text(o["init"]["export_after"])
        if group == "doc_edits" and "in sync" in str(text(s.get("stdout"))):
            in_sync["read as in sync by release 0.1.0"] += 1
            in_sync["of those, the export did not change"] += \
                text(e.get("export_after_edit")) == text(o["init"]["export_after"])
        if again:
            second["second syncs"] += 1
            if not again.get("reports_in_sync"):
                second["not a quiet in sync"] += 1
                second["not quiet, after exit %s" % s.get("exit")] += 1
                if group == "doc_edits" and "files.update" in (again["sync"].get("route") or []):
                    second["a whole replace of the Doc after a Doc edit"] += 1
            reads = [x for x in again["sync"].get("traffic", []) if x.get("call") == "export" and "result" in x]
            if reads and isinstance(text(e.get("export_after")), str):
                same_read["second syncs with an export read"] += 1
                equal = text(reads[0]["result"]) == text(e["export_after"])
                same_read["its first export read is the settled export after the first sync"] += equal
                if not equal:
                    same_read["of the others, the scenario itself writes the Doc between the two syncs (%s)"
                              % eid] += 1
    for c in (alone, second, same_read, in_sync):
        out += ["%s: %d" % kv for kv in c.items()]
    return out


def footer(body: str, own: str | None = None):
    """Where the tool's footer stands in a text, as a range of lines, or None. The footer is the label on a line of
    its own and, under it, three bullet items in the tool's wording. It is the tool's footer in two cases only:
    its address is this Doc's own (`own`), wherever it stands, whatever follows it and whatever a person typed on
    the label's line, which is the tool's text and is written again; or it is a paragraph and a
    list at the margin and outside code, as the reader reads them, and nothing follows it but list items put right
    under its list, which is what a tool that appends a line leaves. The last such is the footer; what follows it
    is body."""
    found = None
    lines = body.split("\n")
    if own:
        for k, line in enumerate(lines):
            rest = [(n, x) for n, x in enumerate(lines[k + 1:k + 8], k + 1) if x.strip()][:3]
            if LABEL in line and len(rest) == 3 and all(x.startswith("* ") for _, x in rest) and \
                    rest[0][1][2:].startswith(MARK) and own in rest[2][1].replace("\\", ""):
                found = (k, rest[2][0] + 1)
        if found:
            return found
    us, _ = units(body)
    for k in range(len(us) - 3):
        label, items, rest = us[k], us[k + 1:k + 4], us[k + 4:]
        if label["kind"][0] != "para" or label["kind"][3:] != (0, 0) or label["text"].strip() != LABEL:
            continue
        if any(x["kind"][:2] != ("item", "bullet") or x["kind"][3:] != (0, 1) for x in items):
            continue
        if not items[0]["text"].startswith(MARK) or "http" not in items[2]["text"]:
            continue
        if all(x["kind"][0] == "item" for x in rest) and (not rest or rest[0]["map"][0] == items[2]["map"][1]):
            found = (label["map"][0], items[2]["map"][1])
    return found


def rule_footer(record, today):
    """The footer's rule on every file of the record and on every export of a Doc that holds a footer; `today` is
    release 0.1.0's own split, to be measured against."""
    out = []
    differ = []
    for cid, c in record.items():
        body = text(c["input"])
        if not isinstance(body, str):
            continue
        new, old = footer(body) is not None, today(body)[1] is not None
        if new != old:
            differ.append("%s (0.1.0: %s, the rule: %s)" % (
                cid, "footer" if old else "body", "footer" if new else "body"))
    out.append("files where the rule and release 0.1.0 differ on whether the file holds a footer: %d: %s" % (
        len(differ), ", ".join(differ)))
    seen = collections.Counter()
    missed, other = [], []
    for cid, c in record.items():
        found = []
        _walk(c.get("tool_footer", {}), found)
        for trail, export, _ in found:
            if LABEL not in export:
                continue
            ids = re.findall(r"https://docs\.google\.com/document/d/[\w-]+", export.replace("\\", ""))
            own = ids[-1] if ids else None  # the record masks every id, so the Doc's own is read off its footer
            at = footer(export, own)
            seen["exports of a Doc with a footer"] += 1
            if at is None:
                missed.append("%s %s" % (cid, "/".join(str(t) for t in trail if isinstance(t, str))[-40:]))
            else:
                lines = export.split("\n")
                seen["footer found"] += 1
                seen["found as the last lines of the text"] += not any(x.strip() for x in lines[at[1]:])
                seen["found with body under it, which stays body"] += any(x.strip() for x in lines[at[1]:])
                if any(x.strip() for x in lines[at[1]:]):
                    other.append("%s %s" % (cid, [t for t in trail if isinstance(t, str)][-1]))
    out += ["%s: %d" % kv for kv in seen.items()]
    out.append("footer not found: %d: %s" % (len(missed), ", ".join(missed[:8])))
    out.append("with body under it: " + ", ".join(sorted(set(other))[:8]))
    return out


def rule_markers(record):
    """Files release 0.1.0 refuses for conflict markers although no sync ever left a conflict in them."""
    cases = []
    for cid, c in record.items():
        again = (c.get("tool", {}).get("observed") or {}).get("sync_again") or {}
        said = str(text(again.get("command", {}).get("stderr")))
        if "conflict markers" in said:
            cases.append(cid)
    return ["files whose first sync after init is refused for marker lines that are their own text: %d: %s" % (
        len(cases), ", ".join(cases))]
