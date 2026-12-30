"""The commands against a fake Drive: the state file, the dry runs, the push guard, the exit codes."""

import collections
import io
import json
import os
import random
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from md2gdoc import (  # noqa: E402
    EXIT_CONFLICT, EXIT_MOVED, EXIT_OK, FILE_MARK, FOOTER_LABEL, FOOTER_LABEL_OLD, FOOTER_MARK, RULES, SCOPE_URL,
    Fallback, Marks,
    _base_id, _steps, anchored_comments, carry_comments, config_dir, doc_view, error_object, inline, main, marks,
    merge3,
    normalize, pending, put_back,
    pending_suggestions,
    _paragraphs, plan_edits, profile_dir, push_form, replay, split_footer, split_group, state_path, token_scope,
    with_footer,
    write_doc, __version__, version_string,
)

import md2gdoc  # noqa: E402

md2gdoc.READ_GAP = 0  # no wait between the two exports of a settled read (PD-005, R1)


# Release A's paths, which every state of rules 1 takes until its take-over (PD-005, R9). This module holds them with
# md2gdoc.TAKE_OVER off for its run, so `init` makes a state of rules 1, as every md2gdoc before release B made one,
# and no command takes it over; tests/test_release_b.py `SwitchedOn` holds every command with the switch on.
RELEASE_A = patch.object(md2gdoc, "TAKE_OVER", False)


def setUpModule():
    RELEASE_A.start()


def tearDownModule():
    RELEASE_A.stop()
FIXTURES = ROOT / "tests" / "fixtures"


_PREFIX = re.compile(r"^((?:    )*(?:[-*+]|\d+[.)]) (?:\[[ xX]\] )?|#{1,6} )?(.*)$")
_MARKUP = re.compile(r"\*\*|~~|`")
_PRESETS = {"BULLET_CHECKBOX": "- [ ] ", "BULLET_DISC_CIRCLE_SQUARE": "* ", "NUMBERED_DECIMAL_ALPHA_ROMAN": "1. "}


class FakeHttpError(Exception):
    """What googleapiclient raises: the status on `resp.status`, the reason in the text."""

    def __init__(self, status, text):
        super().__init__(f"<HttpError {status} {text}>")
        self.resp = type("Resp", (), {"status": status})()


class FakeDoc:
    """A Doc as paragraphs of (prefix, markdown text): the prefix is what the export writes before the text, `# `,
    `- [ ] `, `    - `, or nothing. Indexes count as the Docs API does: the body starts at 1, a paragraph is its
    plain text plus a newline. `updateTextStyle` is ignored, so a paragraph keeps the inline markup it had. A table,
    a fenced block, a quote and a rule are each one paragraph of prefix `BLOCK` holding the lines as written, which
    `documents.get` shows with line breaks inside, so the mapping refuses to read it (PT-055; a real table is its
    own element, fixture 19's); a request that touches one fails the test."""

    BLOCK = "\0"

    def __init__(self, markdown: str):
        lines: list[str] = []
        fence = False
        for line in markdown.rstrip("\n").split("\n"):
            sealed = fence or line.startswith(("|", ">", "```", "---"))
            if line.startswith("```"):
                fence = not fence
            if sealed and lines and lines[-1].startswith(self.BLOCK):
                lines[-1] += "\n" + line
            else:
                lines.append(self.BLOCK + line if sealed else line)
        self.paras = [[self.BLOCK, line[1:]] if line.startswith(self.BLOCK) else list(_PREFIX.match(line).groups(""))
                      for i, line in enumerate(lines) if line.strip() or not (
            (i and lines[i - 1].startswith("#")) or (i + 1 < len(lines) and lines[i + 1].startswith("#")))]

    def text(self, n: int) -> str:
        """Paragraph `n` as `documents.get` holds it, without its newline."""
        prefix, md = self.paras[n]
        return "\u000b" + md.replace("\n", "\u000b") if prefix == self.BLOCK else self.plain(md)

    def untouched(self, ns) -> None:
        for n in ns:
            if self.paras[n][0] == self.BLOCK:
                raise AssertionError(f"a request touches the sealed block {self.paras[n][1]!r}")

    @staticmethod
    def plain(md: str) -> str:
        return _MARKUP.sub("", md)

    @staticmethod
    def md_offset(md: str, plain_offset: int) -> int:
        """The index in the markdown text of the plain-text offset, past any markup before it."""
        i = seen = 0
        while seen < plain_offset or (i < len(md) and _MARKUP.match(md, i)):
            m = _MARKUP.match(md, i)
            if m:
                i = m.end()
            else:
                i, seen = i + 1, seen + 1
        return i

    def locate(self, index: int) -> tuple[int, int]:
        """(paragraph number, plain offset) of a Docs index; the offset equal to the text's length is its newline."""
        at = 1
        for n in range(len(self.paras)):
            size = len(self.text(n)) + 1
            if index < at + size:
                return n, index - at
            at += size
        raise IndexError(index)

    def spanned(self, rng: dict) -> range:
        """The paragraphs a range touches, its end exclusive."""
        return range(self.locate(rng["startIndex"])[0], self.locate(rng["endIndex"] - 1)[0] + 1)

    def markdown(self) -> str:
        """The export's layout: a blank line on each side of a heading, else only an empty paragraph is one."""
        out: list[str] = []
        for prefix, md in self.paras:
            if out and (prefix.startswith("#") or out[-1].startswith("#")) and out[-1] != "":
                out.append("")
            out.append(md if prefix == self.BLOCK else prefix + md)
        return "\n".join(out) + "\n"

    def json(self) -> dict:
        content = [{"startIndex": 0, "endIndex": 1, "sectionBreak": {}}]
        at = 1
        for n, (prefix, md) in enumerate(self.paras):
            plain = self.text(n) + "\n"
            p: dict = {"elements": [{"startIndex": at, "endIndex": at + len(plain),
                                     "textRun": {"content": plain, "textStyle": {}}}],
                       "paragraphStyle": {"namedStyleType": f"HEADING_{len(prefix) - 1}" if prefix.startswith("#")
                                          else "NORMAL_TEXT"}}
            if prefix and not prefix.startswith(("#", self.BLOCK)):
                kind = "box" if "[" in prefix else "ordered" if prefix.lstrip()[0].isdigit() else "bullet"
                p["bullet"] = {"listId": f"kix.{kind}", "nestingLevel": (len(prefix) - len(prefix.lstrip())) // 4}
                if not p["bullet"]["nestingLevel"]:
                    del p["bullet"]["nestingLevel"]
            content.append({"startIndex": at, "endIndex": at + len(plain), "paragraph": p})
            at += len(plain)
        levels = {"box": {"glyphType": "GLYPH_TYPE_UNSPECIFIED"}, "bullet": {"glyphSymbol": "-"},
                  "ordered": {"glyphType": "DECIMAL"}}
        return {"body": {"content": content},
                "lists": {f"kix.{k}": {"listProperties": {"nestingLevels": [v] * 9}} for k, v in levels.items()}}

    def apply(self, req: dict) -> None:
        kind, body = next(iter(req.items()))
        if kind == "insertText":
            n, o = self.locate(body["location"]["index"])
            self.untouched([n])
            prefix, md = self.paras[n]
            i = self.md_offset(md, o)
            parts = body["text"].split("\n")
            self.paras[n][1] = md[:i] + parts[0]
            tail = md[i:]
            for k, part in enumerate(parts[1:], 1):
                self.paras.insert(n + k, [prefix, part + (tail if k == len(parts) - 1 else "")])
            if len(parts) == 1:
                self.paras[n][1] += tail
        elif kind == "deleteContentRange":
            n1, o1 = self.locate(body["range"]["startIndex"])
            n2, o2 = self.locate(body["range"]["endIndex"])
            md1, md2 = self.paras[n1][1], self.paras[n2][1]
            self.untouched(range(n1, n2 + (o2 > 0)))
            if o1 == o2 == 0:  # whole paragraphs: the one after them keeps its own style (PT-052's live run, 4)
                del self.paras[n1:n2]
                return
            self.paras[n1][1] = md1[:self.md_offset(md1, o1)] + md2[self.md_offset(md2, o2):]
            del self.paras[n1 + 1:n2 + 1]
        elif kind == "updateParagraphStyle":
            self.untouched(self.spanned(body["range"]))
            named = body["paragraphStyle"].get("namedStyleType")
            for n in self.spanned(body["range"]) if named else ():  # an indent reset changes nothing here
                prefix = self.paras[n][0]
                self.paras[n][0] = "#" * int(named[-1]) + " " if named.startswith("HEADING_") else (
                    "" if prefix.startswith("#") else prefix)
        elif kind == "deleteParagraphBullets":
            n, _ = self.locate(body["range"]["startIndex"])
            self.untouched([n])
            if not self.paras[n][0].startswith("#"):
                self.paras[n][0] = ""
        elif kind == "createParagraphBullets":  # over every paragraph of the range, a leading tab a level
            self.untouched(self.spanned(body["range"]))
            for n in self.spanned(body["range"]):
                md = self.paras[n][1]
                text = md.lstrip("\t")
                self.paras[n] = ["    " * (len(md) - len(text)) + _PRESETS[body["bulletPreset"]], text]
        elif kind != "updateTextStyle":
            raise ValueError(kind)


class FakeDrive:
    """Holds one Doc as the markdown last written; exports it through fixture 04's known noise. The Docs API side is
    `FakeDoc`; comments are anchored to a text, and a whole replace orphans them as Google does."""

    def __init__(self):
        self.docs: dict[str, str] = {}
        self.versions: dict[str, int] = {}
        self.revisions: dict[str, int] = {}
        self.comments: dict[str, list[dict]] = {}
        self.suggestions: dict[str, list[tuple[str, str]]] = {}  # per Doc: (suggestion id, its text)
        self.calls: list[str] = []
        self.docs_api_enabled = True
        self.viewer = False  # a profile that may only view the Doc: Google refuses the view that shows suggestions

    @staticmethod
    def imported(markdown):
        """What Google's import makes of the markdown (fixture 15): an HTML comment block is dropped, a resolved task
        line `- [-]` is an open box, and an empty paragraph goes between a paragraph and the list that follows it."""
        text = re.sub(r"^((?:    )*- )\[-\] ", r"\1[ ] ", doc_view(markdown), flags=re.M)
        out: list[str] = []
        for line in text.split("\n"):
            if line.startswith("- ") and out and out[-1] and not out[-1].startswith(("-", " ", "#")):
                out.append("")
            elif line and not line.startswith(("-", " ", "#", "`")) and out and out[-1].startswith(("- ", "  ")):
                line = "  " + line  # a lazy continuation line under an item comes back indented (fixture 15)
            out.append(line)
        return "\n".join(out)

    def create(self, name, markdown, folder):
        self.calls.append("create")
        doc_id = f"doc-{len(self.docs) + 1}"
        self.docs[doc_id], self.versions[doc_id] = self.imported(markdown), 5
        return {"doc_id": doc_id, "link": f"https://docs.google.com/document/d/{doc_id}/edit", "version": 5}

    def export(self, doc_id):
        """The converter's habit on the way out: a bold heading; the blank line before a list is put in on the way in
        (`imported`), where Google puts it (chadkit/work/PT-034/probe-paragraphs.out.txt)."""
        self.calls.append("export")
        return "\n".join(f"# **{line[2:]}**" if line.startswith("# ") else line
                          for line in self.docs[doc_id].split("\n"))

    def update(self, doc_id, markdown):
        self.calls.append("update")
        self.sent = markdown  # the payload as given, before the fake import
        self.docs[doc_id] = self.imported(markdown)
        self.versions[doc_id] += 1
        self.revisions[doc_id] = self.revisions.get(doc_id, 0) + 1
        for c in self.comments.get(doc_id, []):
            c["anchored"] = None
        return self.versions[doc_id]

    def version(self, doc_id):
        return self.versions[doc_id]

    def lookup(self, doc_id):
        self.calls.append("lookup")
        if doc_id not in self.docs:
            raise KeyError(doc_id)  # Google answers 404; the fake has no HttpError
        return {"doc_id": doc_id, "link": f"https://docs.google.com/document/d/{doc_id}/edit",
                "version": self.versions[doc_id]}

    def get_doc(self, doc_id, comments=False):
        self.calls.append("get_doc")
        if not self.docs_api_enabled:
            raise FakeHttpError(403, "Google Docs API has not been used in project ... accessNotConfigured")
        if self.viewer:
            raise FakeHttpError(403, "The caller does not have permission")
        doc = FakeDoc(self.docs[doc_id]).json()
        doc["revisionId"] = f"rev-{self.revisions.get(doc_id, 0)}"
        for sid, text in self.suggestions.get(doc_id, []):  # on the run that holds the text, as Google marks it
            run = next(el["paragraph"]["elements"][0]["textRun"] for el in doc["body"]["content"]
                       if "paragraph" in el and text in el["paragraph"]["elements"][0]["textRun"]["content"])
            run.setdefault("suggestedInsertionIds", []).append(sid)
        if not comments:
            return doc
        body = "".join(el["paragraph"]["elements"][0]["textRun"]["content"] for el in doc["body"]["content"][1:])
        anchors, threads = {}, []
        for c in self.comments.get(doc_id, []):
            if c["anchored"] is not None and c["anchored"] in body:
                i = body.index(c["anchored"]) + 1
                anchors[f"anchor-{c['id']}"] = {"ranges": [{"startIndex": i, "endIndex": i + len(c["anchored"])}]}
            threads.append({"commentId": c["id"], "status": c.get("status", "OPEN"), "anchorId": f"anchor-{c['id']}",
                            "headPost": {"author": {"displayName": c["author"]}, "content": c["content"]},
                            "replies": [{"author": {"displayName": a}, "content": t} for a, t in c["replies"]]})
        return {"tabs": [{"documentTab": {"body": doc["body"], "commentAnchors": anchors}}], "comments": threads}

    def batch_update(self, doc_id, requests, revision_id=None):
        self.calls.append("batch_update")
        if revision_id and revision_id != f"rev-{self.revisions.get(doc_id, 0)}":
            raise FakeHttpError(400, "The provided revision ID does not match the latest revision")
        doc = FakeDoc(self.docs[doc_id])
        for req in requests:
            doc.apply(req)
        self.docs[doc_id] = doc.markdown()
        self.versions[doc_id] += 1
        self.revisions[doc_id] = self.revisions.get(doc_id, 0) + 1
        return {}

    def comment_in_ui(self, doc_id, anchored, content, author="A Reader", replies=()):
        cs = self.comments.setdefault(doc_id, [])
        cs.append({"id": f"c{len(cs) + 1}", "author": author, "content": content, "anchored": anchored,
                   "replies": list(replies)})

    def insert_comment(self, doc_id, start, end, content):
        self.calls.append("insert_comment")
        body = "".join(FakeDoc.plain(md) + "\n" for _, md in FakeDoc(self.docs[doc_id]).paras)
        self.comment_in_ui(doc_id, body[start - 1:end - 1], content, author="token user")
        return self.comments[doc_id][-1]["id"]

    def reply(self, doc_id, comment_id, content):
        self.calls.append("reply")
        next(c for c in self.comments[doc_id] if c["id"] == comment_id)["replies"].append(("token user", content))

    def delete_comment(self, doc_id, comment_id):
        self.calls.append("delete_comment")
        c = next(c for c in self.comments[doc_id] if c["id"] == comment_id)
        if c["author"] != "token user":
            raise FakeHttpError(403, "The caller does not have permission to delete this comment")
        self.comments[doc_id].remove(c)

    def make_by_hand(self, markdown):
        """A Doc the script did not create, as the Docs UI would leave it."""
        doc_id = f"hand-{len(self.docs) + 1}"
        self.docs[doc_id], self.versions[doc_id] = markdown, 2
        return doc_id

    def edit_in_ui(self, doc_id, old, new):
        self.docs[doc_id] = self.docs[doc_id].replace(old, new)
        self.versions[doc_id] += 1
        self.revisions[doc_id] = self.revisions.get(doc_id, 0) + 1

    def suggest_in_ui(self, doc_id, old, new):
        """A suggestion typed in the Doc's Suggesting mode: the export shows it as accepted, `documents.get` marks
        its run with the suggestion's id."""
        self.edit_in_ui(doc_id, old, new)
        ids = self.suggestions.setdefault(doc_id, [])
        ids.append((f"suggest.{len(ids) + 1}", new.replace(old, "").strip() or new))


class _WithDoc(unittest.TestCase):
    footer = False  # the footer is on by default; these tests pin the rest of the commands without it (Footer has it)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.md = Path(self.tmp.name) / "tasks.md"
        self.md.write_text((FIXTURES / "04-task-list.in.md").read_text(encoding="utf-8"), encoding="utf-8")
        self.drive = FakeDrive()

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, *argv):
        if not self.footer and argv[0] in ("init", "pull", "push", "sync") and "--no-footer" not in argv:
            argv = (*argv, "--no-footer")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv), drive=lambda account, scope: self.drive)
        return code, out.getvalue(), err.getvalue()


class Commands(_WithDoc):
    def test_init_creates_the_doc_and_the_state_file(self):
        code, out, err = self.run_cmd("init", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("created https://docs.google.com/document/d/doc-1/edit", out)
        self.assertEqual(err, "")
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual(state["doc_id"], "doc-1")
        self.assertEqual(state["snapshot"], normalize(self.md.read_text(encoding="utf-8")))
        self.assertEqual(self.drive.docs["doc-1"], push_form(self.md.read_text(encoding="utf-8")))
        self.assertEqual(self.drive.calls, ["create", "export", "get_doc", "export"])  # a settled read (R1)

    def test_init_dry_run_touches_nothing(self):
        code, out, _ = self.run_cmd("init", str(self.md), "--dry-run")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("would create Doc 'tasks'", out)
        self.assertFalse(state_path(self.md).exists())
        self.assertEqual(self.drive.calls, [])

    def test_init_refuses_a_second_time(self):
        self.run_cmd("init", str(self.md))
        with self.assertRaises(SystemExit) as e:
            self.run_cmd("init", str(self.md))
        self.assertIn("already has a Doc", str(e.exception))

    def test_init_doc_attaches_a_hand_made_doc_and_pulls_its_text(self):
        doc_id = self.drive.make_by_hand(self.md.read_text(encoding="utf-8"))
        new = Path(self.tmp.name) / "hand.md"
        code, out, err = self.run_cmd("init", str(new), "--doc", doc_id)
        self.assertEqual(code, EXIT_OK)
        self.assertIn(f"attached {new} to https://docs.google.com/document/d/{doc_id}/edit", out)
        self.assertEqual(err, "")
        # the export first, for its error on a Doc the app may not open; then the settled read (R1)
        self.assertEqual(self.drive.calls, ["export", "export", "get_doc", "export", "lookup"])
        state = json.loads(state_path(new).read_text(encoding="utf-8"))
        self.assertEqual((state["doc_id"], state["version"]), (doc_id, 2))
        self.assertEqual(new.read_text(encoding="utf-8"), state["snapshot"])
        self.assertEqual(state["local"], state["snapshot"])
        self.assertEqual(state["snapshot"], normalize(self.md.read_text(encoding="utf-8")))
        new.write_text(new.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001"), encoding="utf-8")
        self.drive.edit_in_ui(doc_id, "- [ ] T-002", "- [x] T-002")
        code, out, _ = self.run_cmd("sync", str(new))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("- [x] T-001", self.drive.docs[doc_id])
        self.assertIn("- [x] T-002", new.read_text(encoding="utf-8"))

    def test_init_doc_takes_an_empty_file_and_refuses_a_filled_one(self):
        doc_id = self.drive.make_by_hand("# hand\n")
        empty = Path(self.tmp.name) / "empty.md"
        empty.write_text("\n", encoding="utf-8")
        code, _, _ = self.run_cmd("init", str(empty), "--doc", doc_id)
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(empty.read_text(encoding="utf-8"), "# hand\n")
        with self.assertRaises(SystemExit) as e:
            self.run_cmd("init", str(self.md), "--doc", doc_id)
        self.assertIn("exists and is not empty", str(e.exception))
        self.assertFalse(state_path(self.md).exists())

    def test_init_doc_refuses_the_create_options_and_dry_runs_offline(self):
        with self.assertRaises(SystemExit) as e:
            self.run_cmd("init", str(self.md), "--doc", "hand-9", "--name", "x")
        self.assertIn("--name and --folder are for creating one", str(e.exception))
        new = Path(self.tmp.name) / "hand.md"
        code, out, _ = self.run_cmd("init", str(new), "--doc", "hand-9", "--dry-run", "--json")
        self.assertEqual(code, EXIT_OK)
        obj = json.loads(out)
        self.assertEqual((obj["reason"], obj["doc_id"], obj["written"]), ("attached", "hand-9", False))
        self.assertFalse(new.exists())
        self.assertEqual(self.drive.calls, [])

    def test_status_names_the_side_that_changed(self):
        self.run_cmd("init", str(self.md))
        code, out, _ = self.run_cmd("status", str(self.md))
        self.assertIn("tasks.md: unchanged", out)
        self.assertIn("unchanged (version 5 -> 5)", out)
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001"), encoding="utf-8")
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        code, out, _ = self.run_cmd("status", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("tasks.md: changed", out)
        self.assertIn("changed (version 5 -> 6)", out)
        code, out, _ = self.run_cmd("status", str(self.md), "--dry-run")
        self.assertNotIn("Doc ", out)

    def test_push_is_skipped_when_nothing_changed(self):
        self.run_cmd("init", str(self.md))
        self.drive.calls.clear()
        code, out, _ = self.run_cmd("push", str(self.md))
        self.assertEqual((code, self.drive.calls), (EXIT_OK, []))
        self.assertIn("nothing to push", out)

    def test_push_is_skipped_again_after_the_converter_changed_the_text(self):
        self.run_cmd("init", str(self.md))
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001")
                           + "- [ ] T-004 right after the paragraph\n", encoding="utf-8")  # the tick: a whole replace
        code, _, err = self.run_cmd("push", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("the Doc holds a different text", err)
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertNotEqual(state["snapshot"], state["local"])
        code, out, _ = self.run_cmd("push", str(self.md))
        self.assertIn("nothing to push", out)
        self.assertEqual(self.drive.versions["doc-1"], 6)
        code, out, _ = self.run_cmd("status", str(self.md))
        self.assertIn("tasks.md: unchanged", out)
        self.assertIn("Doc https://docs.google.com/document/d/doc-1/edit: unchanged", out)

    def test_push_replaces_the_doc_and_stores_the_new_snapshot(self):
        self.run_cmd("init", str(self.md))
        self.md.write_text(self.md.read_text(encoding="utf-8") + "\n- [ ] T-004 added locally\n", encoding="utf-8")
        code, out, _ = self.run_cmd("push", str(self.md), "--dry-run")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("+- [ ] T-004 added locally", out)
        self.assertNotIn("update", self.drive.calls)
        code, out, err = self.run_cmd("push", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn("T-004 added locally", self.drive.docs["doc-1"])
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual((state["version"], state["snapshot"]), (6, normalize(self.md.read_text(encoding="utf-8"))))

    def test_push_is_refused_while_the_doc_holds_a_pending_suggestion(self):
        self.run_cmd("init", str(self.md))
        text = self.md.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001")
        self.md.write_text(text, encoding="utf-8")
        self.drive.suggest_in_ui("doc-1", "Call the vendor", "Call the vendor SUGGESTED")
        before = self.drive.docs["doc-1"]
        for argv in (("push", str(self.md)), ("push", str(self.md), "--dry-run")):
            code, out, err = self.run_cmd(*argv)
            self.assertEqual((code, out), (EXIT_MOVED, ""))
            self.assertEqual(err.rstrip("\n"), "push refused: the Doc holds 1 pending suggestion, which its export "
                             "cannot tell from its text; accept or reject it in the Doc, then run again")
        self.assertEqual(self.drive.docs["doc-1"], before)
        self.assertFalse({"update", "batch_update"} & set(self.drive.calls))
        code, out, err = self.run_cmd("push", str(self.md), "--json")
        obj = json.loads(out)
        self.assertEqual((code, err, obj["reason"], obj["suggestions"]), (EXIT_MOVED, "", "refused_suggestions", 1))
        self.assertNotIn("pushed", obj)
        self.drive.suggestions.clear()  # rejected in the Doc
        self.drive.edit_in_ui("doc-1", "Call the vendor SUGGESTED", "Call the vendor")
        code, _, err = self.run_cmd("push", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))

    def test_push_is_refused_when_the_doc_moved(self):
        self.run_cmd("init", str(self.md))
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001"), encoding="utf-8")
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        code, _, err = self.run_cmd("push", str(self.md))
        self.assertEqual(code, EXIT_MOVED)
        self.assertIn("push refused", err)
        self.assertNotIn("update", self.drive.calls)

    def test_pull_is_refused_when_the_file_changed_unless_forced(self):
        self.run_cmd("init", str(self.md))
        self.md.write_text(self.md.read_text(encoding="utf-8") + "- [ ] T-006 added locally\n", encoding="utf-8")
        code, _, err = self.run_cmd("pull", str(self.md))
        self.assertEqual(code, EXIT_MOVED)
        self.assertIn("pull refused", err)
        self.assertIn("T-006", self.md.read_text(encoding="utf-8"))
        code, out, _ = self.run_cmd("pull", str(self.md), "--dry-run")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("-- [ ] T-006 added locally", out)
        code, _, _ = self.run_cmd("pull", str(self.md), "--force")
        self.assertEqual(code, EXIT_OK)
        self.assertNotIn("T-006", self.md.read_text(encoding="utf-8"))

    def test_init_doc_stops_while_the_doc_holds_a_pending_suggestion(self):
        doc_id = self.drive.make_by_hand(self.md.read_text(encoding="utf-8"))
        self.drive.suggest_in_ui(doc_id, "Call the vendor", "Call the vendor SUGGESTED")
        new = Path(self.tmp.name) / "hand.md"
        code, out, err = self.run_cmd("init", str(new), "--doc", doc_id)
        self.assertEqual((code, out, self.drive.calls), (EXIT_MOVED, "", ["export", "export", "get_doc"]))
        self.assertIn("init refused: the Doc holds 1 pending suggestion", err)
        self.assertFalse(new.exists())
        self.assertFalse(state_path(new).exists())

    def test_pull_and_sync_stop_while_the_doc_holds_a_pending_suggestion(self):
        self.run_cmd("init", str(self.md))
        self.drive.suggest_in_ui("doc-1", "Call the vendor", "Call the vendor SUGGESTED")
        before = self.md.read_text(encoding="utf-8")
        for argv in (("pull",), ("pull", "--dry-run"), ("pull", "--force"), ("sync",), ("sync", "--dry-run")):
            self.drive.calls.clear()
            code, out, err = self.run_cmd(*argv, str(self.md))
            self.assertEqual((code, out, self.drive.calls), (EXIT_MOVED, "", ["export", "get_doc"]), argv)
            self.assertEqual(err, f"{argv[0]} refused: the Doc holds 1 pending suggestion, which its export cannot "
                                  "tell from its text; accept or reject it in the Doc, then run again\n", argv)
        self.assertEqual(self.md.read_text(encoding="utf-8"), before)
        self.drive.suggest_in_ui("doc-1", "## Notes", "## Notes\n\nA second one.")
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertIn("holds 2 pending suggestions, which its export cannot tell from its text; accept or reject "
                      "them", err)
        self.drive.suggestions.clear()  # accepted in the Doc
        code, out, _ = self.run_cmd("pull", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Call the vendor SUGGESTED", self.md.read_text(encoding="utf-8"))

    def test_without_the_docs_api_a_pull_warns_that_suggestions_went_unchecked(self):
        self.run_cmd("init", str(self.md))
        self.drive.docs_api_enabled = False
        self.drive.suggest_in_ui("doc-1", "Call the vendor", "Call the vendor SUGGESTED")
        code, out, err = self.run_cmd("pull", str(self.md))
        self.assertEqual((code, out), (EXIT_OK, f"pulled {self.md}: changed\n"))
        self.assertEqual(err, "the Doc was not checked for pending suggestions, which its export cannot tell from "
                              "its text: the Docs API is not enabled in the Cloud project (docs/setup.md)\n")
        self.assertIn("SUGGESTED", self.md.read_text(encoding="utf-8"))
        code, out, err = self.run_cmd("sync", str(self.md), "--json")
        result = json.loads(out)
        self.assertEqual((code, err, result["reason"], result["suggestions"]), (EXIT_OK, "", "in_sync", None))
        self.assertEqual(result["warnings"], [result["message"].split("\n")[0]])
        self.assertIn("not checked", result["message"])
        self.drive.docs_api_enabled, self.drive.viewer = True, True
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, out),
                         (EXIT_OK, f"in sync: neither {self.md} nor the Doc changed since the last sync\n"))
        self.assertEqual(err, "the Doc was not checked for pending suggestions, which its export cannot tell from "
                              "its text: this profile's access to the Doc shows none (Google refused the view that "
                              "would, as for a viewer)\n")

    def test_pull_writes_the_normalized_export(self):
        self.run_cmd("init", str(self.md))
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        code, out, _ = self.run_cmd("pull", str(self.md), "--dry-run")
        self.assertIn("+- [x] T-002", out)
        self.assertNotIn("- [x] T-002", self.md.read_text(encoding="utf-8"))
        code, out, _ = self.run_cmd("pull", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("pulled", out)
        self.assertIn("- [x] T-002", self.md.read_text(encoding="utf-8"))
        self.assertNotIn("**", self.md.read_text(encoding="utf-8").split("\n")[0])
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        text = self.md.read_text(encoding="utf-8")
        self.assertEqual((state["version"], state["snapshot"], state["local"]), (6, text, text))
        self.assertEqual(sorted(state), ["doc_id", "footer", "link", "local", "rules", "snapshot", "version"])

    def test_help_covers_setup_files_and_exit_codes(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as e:
            main(["--help"])
        self.assertEqual(e.exception.code, 0)
        for word in ("setup", "client_secret.json", "token.json", ".gdoc.json", "exit codes", "3  refused", "sync FILE",
                     "--json",
                     "--account", "--scope", "MD2GDOC_CONFIG_DIR", "MD2GDOC_ACCOUNT", "%APPDATA%", "pip install"):
            self.assertIn(word, out.getvalue())

    def test_a_usage_error_exits_1_not_2(self):
        for argv in (["bogus"], ["push"], []):
            err = io.StringIO()
            with redirect_stderr(err), self.assertRaises(SystemExit) as e:
                main(argv)
            self.assertEqual(e.exception.code, f"md2gdoc: {e.exception.code[9:]}", argv)
            self.assertIn("usage:", err.getvalue())

    def test_a_crlf_file_is_read_and_written_as_crlf_and_the_state_file_as_lf(self):
        self.md.write_bytes(self.md.read_text(encoding="utf-8").replace("\n", "\r\n").encode())
        self.run_cmd("init", str(self.md))
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual(state["local"], normalize((FIXTURES / "04-task-list.in.md").read_text(encoding="utf-8")))
        self.assertNotIn("\r", self.drive.docs["doc-1"])
        self.assertNotIn(b"\r", state_path(self.md).read_bytes())
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        code, _, _ = self.run_cmd("pull", str(self.md))
        self.assertEqual(code, EXIT_OK)
        raw = self.md.read_bytes()
        self.assertIn(b"- [x] T-002", raw)
        self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"))
        code, out, _ = self.run_cmd("status", str(self.md))
        self.assertIn("tasks.md: unchanged", out)
        lf = Path(self.tmp.name) / "lf.md"
        lf.write_bytes(b"# T\n\n- [ ] a\n")
        self.run_cmd("init", str(lf))
        self.drive.edit_in_ui("doc-2", "- [ ] a", "- [x] a")
        self.run_cmd("pull", str(lf))
        self.assertNotIn(b"\r", lf.read_bytes())

    def test_a_missing_state_file_is_an_error(self):
        with self.assertRaises(SystemExit) as e:
            self.run_cmd("status", str(self.md))
        self.assertIn("no state file", str(e.exception))


class Sync(_WithDoc):
    """`sync` against the fake Drive: both sides merged, conflicts marked, the guard, the re-pull."""

    def setUp(self):
        super().setUp()
        self.run_cmd("init", str(self.md))
        self.drive.calls.clear()

    def edit_local(self, old, new):
        self.md.write_text(self.md.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")

    def test_in_sync_touches_nothing(self):
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, self.drive.calls), (EXIT_OK, ["export", "get_doc", "export"]))  # a settled read
        self.assertIn("in sync", out)

    def test_both_sides_edits_are_merged_written_and_pushed(self):
        self.edit_local("- [ ] T-001", "- [x] T-001")
        self.edit_local("- [x] T-003 Done item", "- [x] T-003 Reworded locally, done item")
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        self.drive.edit_in_ui("doc-1", "## Notes", "- [ ] T-004 typed in the Doc\n\n## Notes")
        code, out, err = self.run_cmd("sync", str(self.md), "--dry-run")
        self.assertEqual((code, self.drive.calls), (EXIT_OK, ["export", "get_doc", "export"]))  # reads, no write
        self.assertIn("+- [x] T-002", out)
        self.assertIn("+- [x] T-001", out)
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        text = self.md.read_text(encoding="utf-8")
        for line in ("- [x] T-001", "- [x] T-002", "- [x] T-003 Reworded locally", "- [ ] T-004 typed in the Doc"):
            self.assertIn(line, text)
        self.assertEqual(self.drive.docs["doc-1"], push_form(text))
        # each run takes a settled read first (R1), which the edits are planned against; then the tick that sends it
        # to the whole replace, the guard export before one, the comments read, the replace and the settled read
        # after it
        self.assertEqual(self.drive.calls, ["export", "get_doc", "export", "export", "get_doc", "export", "export",
                                            "get_doc", "update", "export", "get_doc", "export"])  # the dry run first
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual((state["version"], state["local"], state["snapshot"]), (8, text, text))
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)

    def test_a_doc_only_change_is_pulled_and_nothing_pushed(self):
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, self.drive.calls), (EXIT_OK, ["export", "get_doc", "export"]))
        self.assertIn("pulled, nothing to push", out)
        self.assertIn("- [x] T-002", self.md.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(state_path(self.md).read_text(encoding="utf-8"))["version"], 6)

    def test_a_conflict_is_written_with_markers_exit_2_and_nothing_pushed(self):
        self.edit_local("Call the vendor", "Call the vendor, ours")
        self.drive.edit_in_ui("doc-1", "Call the vendor", "Call the vendor, theirs")
        code, out, err = self.run_cmd("sync", str(self.md), "--dry-run")
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn("would write", err)
        self.assertIn("Call the vendor, ours", self.md.read_text(encoding="utf-8"))
        self.assertNotIn("<<<<<<<", self.md.read_text(encoding="utf-8"))
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn("conflict: 1 place", err)
        self.assertNotIn("update", self.drive.calls)
        self.assertIn("<<<<<<< api-edited\n- [ ] T-002 Call the vendor, ours (due 2026-10-24)\n=======\n"
                      "- [ ] T-002 Call the vendor, theirs (due 2026-10-24)\n>>>>>>> hand-edited\n",
                      self.md.read_text(encoding="utf-8"))
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn("holds conflict markers", err)
        self.assertEqual(self.drive.calls, ["export", "get_doc", "export", "export", "get_doc", "export"])

    # A resolved conflict stays resolved (PT-070, PD-004): the sync that writes the markers keeps the Doc's text of
    # that moment in the state file, `pending`, and the next sync reads the file against it.
    T2 = "- [ ] T-002 Call the vendor{} (due 2026-10-24)"
    T3 = "- [x] T-003 Done item{} with `inline code` and **bold**"
    T4 = "- [x] T-004 Added in the {}"  # ticked as the line above it, which a line added there comes back as
    BLOCK = re.compile(r"<<<<<<< api-edited\n.*?\n>>>>>>> hand-edited\n", re.S)
    ANSWERS = (", ours", ", theirs", ", ours and theirs")

    def state(self):
        return json.loads(state_path(self.md).read_text(encoding="utf-8"))

    def text(self):
        return self.md.read_text(encoding="utf-8")

    def conflict(self, places=1):
        """Both sides change T-002's line; the sync marks it, pushes nothing and keeps the base it had."""
        before = self.state()
        doc = self.drive.docs["doc-1"]
        self.edit_local("Call the vendor", "Call the vendor, ours")
        self.drive.edit_in_ui("doc-1", "Call the vendor", "Call the vendor, theirs")
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn(f"conflict: {places} place", err)
        self.assertIn("nothing pushed. Remove the markers, keeping the lines you want, and sync again", err)
        self.assertEqual(self.text().count("<<<<<<< api-edited\n"), places)
        state = self.state()
        waits = state.pop("pending")
        self.assertEqual(state, before)
        self.assertEqual(sorted(waits), ["base", "local", "snapshot", "steps"])
        self.assertIn(self.T2.format(", theirs"), waits["local"])
        self.assertIn(self.T2.format(", theirs"), waits["snapshot"])
        self.assertEqual(self.drive.docs["doc-1"].replace(", theirs", ""), doc.replace(", theirs", ""))  # not written

    def resolve(self, *lines):
        """Each marked place in the file, in order, replaced by one line, or by none."""
        text = self.text()
        for line in lines:
            text = self.BLOCK.sub(lambda m: line + "\n" if line else "", text, count=1)
        self.assertNotIn("<<<<<<<", text)
        self.md.write_text(text, encoding="utf-8")

    def synced(self, *held, gone=()):
        """The sync after the markers are gone: exit 0, both sides hold each line of `held` once and none of
        `gone`, nothing is left to resolve, and one more sync finds nothing to do."""
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        text = self.text()
        self.assertNotIn("<<<<<<<", text)
        for line in held:
            self.assertEqual((text.count(line + "\n"), self.drive.docs["doc-1"].count(line + "\n")), (1, 1), line)
        for line in gone:
            self.assertNotIn(line, text + self.drive.docs["doc-1"])
        self.assertEqual(self.drive.docs["doc-1"], push_form(text))
        state = self.state()
        self.assertNotIn("pending", state)
        self.assertEqual(state["local"], text)
        self.assertIn("in sync", self.run_cmd("sync", str(self.md))[1])
        return out

    def test_a_conflict_resolved_to_the_files_version_is_pushed_at_the_next_sync(self):
        self.conflict()
        self.resolve(self.T2.format(", ours"))
        out = self.synced(self.T2.format(", ours"), gone=["theirs"])
        self.assertIn("synced https://docs.google.com/document/d/doc-1/edit by ", out)

    def test_a_conflict_resolved_to_a_mix_of_both_is_pushed_at_the_next_sync(self):
        self.conflict()
        self.resolve(self.T2.format(", ours and theirs"))
        self.synced(self.T2.format(", ours and theirs"))

    def test_a_conflict_resolved_to_the_docs_version_is_in_sync_and_ends(self):
        self.conflict()
        self.resolve(self.T2.format(", theirs"))
        self.drive.calls.clear()
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn("in sync", out)
        self.assertEqual(self.drive.calls, ["export", "get_doc", "export"])  # nothing written on either side
        state = self.state()
        self.assertNotIn("pending", state)  # the in-sync return ends it too
        self.assertEqual((state["local"], state["version"]), (self.text(), self.drive.versions["doc-1"]))
        self.synced(self.T2.format(", theirs"))

    def test_a_marked_place_put_back_as_it_was_before_both_changes_is_the_files_too(self):
        # every answer at a marked place is the file's, the old line among them, alone or with a change beside it
        for beside in ("", ", edited beside the answer,"):
            with self.subTest(beside=beside):
                self.conflict()
                self.resolve(self.T2.format(""))
                self.edit_local("T-003 Done item", "T-003 Done item" + beside)
                self.synced(self.T2.format(""), self.T3.format(beside), gone=["ours", "theirs"])
                self.tearDown()
                self.setUp()

    def test_a_place_the_doc_changed_again_is_marked_again_with_its_new_version(self):
        base = self.state()
        self.conflict()
        self.resolve(self.T2.format(", ours"))
        self.drive.edit_in_ui("doc-1", "vendor, theirs", "vendor, theirs again")
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn("<<<<<<< api-edited\n" + self.T2.format(", ours") + "\n=======\n"
                      + self.T2.format(", theirs again") + "\n>>>>>>> hand-edited\n", self.text())
        state = self.state()
        self.assertIn(self.T2.format(", theirs again"), state.pop("pending")["local"])
        self.assertEqual(state, base)  # the base of the last sync that completed, still
        self.assertIn("vendor, theirs again", self.drive.docs["doc-1"])  # nothing pushed
        self.resolve(self.T2.format(", ours"))
        self.synced(self.T2.format(", ours"), gone=["theirs"])

    def test_a_file_restored_to_before_the_markers_keeps_the_docs_other_changes(self):
        self.drive.edit_in_ui("doc-1", "Last synced: 2026-10-21", "Last synced: 2026-12-04")
        self.drive.edit_in_ui("doc-1", "and **bold**\n", "and **bold**\n" + self.T4.format("Doc") + "\n")
        self.edit_local("Call the vendor", "Call the vendor, ours")
        self.edit_local("a_snake_case word.", "a_snake_case word, in the file.")
        restored = self.text()
        self.edit_local("Call the vendor, ours", "Call the vendor")
        self.conflict()
        self.assertIn("Last synced: 2026-12-04", self.text())  # merged beside the markers
        self.md.write_text(restored, encoding="utf-8")  # as from git, or written again from its source
        self.synced("Last synced: 2026-12-04", self.T4.format("Doc"), self.T2.format(", ours"),
                    "Plain paragraph with a - dash, an & ampersand, 50% and a_snake_case word, in the file.",
                    gone=["theirs", "2026-10-21"])

    def test_a_file_restored_after_two_conflicts_keeps_what_the_doc_changed_before_each(self):
        self.drive.edit_in_ui("doc-1", "Last synced: 2026-10-21", "Last synced: 2026-12-04")
        self.edit_local("Call the vendor", "Call the vendor, ours")
        restored = self.text()
        self.edit_local("Call the vendor, ours", "Call the vendor")
        self.conflict()
        self.resolve(self.T2.format(", ours"))
        self.drive.edit_in_ui("doc-1", "vendor, theirs", "vendor, theirs again")
        self.drive.edit_in_ui("doc-1", "Last synced: 2026-12-04", "Last synced: 2026-12-05")
        self.drive.edit_in_ui("doc-1", "and **bold**\n", "and **bold**\n" + self.T4.format("Doc") + "\n")
        code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertEqual(len(self.state()["pending"]["steps"]), 2)
        self.md.write_text(restored, encoding="utf-8")
        self.synced("Last synced: 2026-12-05", self.T4.format("Doc"), self.T2.format(", ours"),
                    gone=["theirs", "2026-10-21", "2026-12-04"])

    def test_a_line_the_doc_added_beside_a_conflict_is_there_once_whatever_is_kept(self):
        # the file edits T-003 and the Doc adds a line under it: no conflict there, and the sync that marks T-002
        # writes the Doc's line into the file. Merged again from the old base, it was written twice (PLR-20261204-02).
        for answer in self.ANSWERS:
            with self.subTest(answer=answer):
                self.edit_local("T-003 Done item", "T-003 Done item, edited in the file,")
                self.drive.edit_in_ui("doc-1", "and **bold**\n", "and **bold**\n" + self.T4.format("Doc") + "\n")
                self.conflict()
                self.assertEqual(self.text().count(self.T4.format("Doc")), 1)
                self.resolve(self.T2.format(answer))
                self.synced(self.T2.format(answer), self.T4.format("Doc"), self.T3.format(", edited in the file,"))
                self.tearDown()
                self.setUp()  # a new file and Doc for the next answer

    def test_a_line_the_file_added_beside_a_doc_edit_beside_a_conflict_is_no_new_conflict(self):
        # the mirror: the Doc edits T-003 and the file adds a line under it. Merged again from the old base, the
        # place the first sync had merged was marked at the next (PLR-20261204-02).
        for answer in self.ANSWERS:
            with self.subTest(answer=answer):
                self.drive.edit_in_ui("doc-1", "T-003 Done item", "T-003 Done item, edited in the Doc,")
                self.edit_local("and **bold**\n", "and **bold**\n" + self.T4.format("file") + "\n")
                self.conflict()
                self.resolve(self.T2.format(answer))
                self.synced(self.T2.format(answer), self.T4.format("file"), self.T3.format(", edited in the Doc,"))
                self.tearDown()
                self.setUp()

    def test_a_line_the_doc_added_and_the_answer_deleted_comes_back_once(self):
        self.drive.edit_in_ui("doc-1", "and **bold**\n", "and **bold**\n" + self.T4.format("Doc") + "\n")
        self.conflict()
        self.resolve(self.T2.format(", ours"))
        self.edit_local(self.T4.format("Doc") + "\n", "")  # reads as a file restored to before the Doc's line
        self.synced(self.T2.format(", ours"), self.T4.format("Doc"))
        self.edit_local(self.T4.format("Doc") + "\n", "")  # after that sync, a change of the file's like any other
        self.synced(self.T2.format(", ours"), gone=["T-004"])

    def test_two_conflicts_resolved_in_one_file_are_both_taken(self):
        self.edit_local("a_snake_case word.", "a_snake_case word, ours.")
        self.drive.edit_in_ui("doc-1", "a_snake_case word.", "a_snake_case word, theirs.")
        self.conflict(places=2)
        self.resolve(self.T2.format(", ours"), "Plain paragraph, rewritten after reading both.")
        self.synced(self.T2.format(", ours"), "Plain paragraph, rewritten after reading both.", gone=["theirs"])

    def test_a_place_already_answered_stays_so_when_another_is_marked_again(self):
        self.edit_local("a_snake_case word.", "a_snake_case word, ours.")
        self.drive.edit_in_ui("doc-1", "a_snake_case word.", "a_snake_case word, theirs.")
        self.conflict(places=2)
        self.resolve(self.T2.format(", ours"), "Plain paragraph, rewritten after reading both.")
        self.drive.edit_in_ui("doc-1", "vendor, theirs", "vendor, theirs again")
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn("conflict: 1 place", err)
        text = self.text()
        self.assertEqual((text.count("<<<<<<<"), "Plain paragraph, rewritten after reading both.\n" in text), (1, True))
        self.resolve(self.T2.format(", theirs again"))
        self.synced(self.T2.format(", theirs again"), "Plain paragraph, rewritten after reading both.")

    def test_a_dry_run_conflict_keeps_nothing_and_a_dry_run_after_one_ends_nothing(self):
        self.edit_local("Call the vendor", "Call the vendor, ours")
        self.drive.edit_in_ui("doc-1", "Call the vendor", "Call the vendor, theirs")
        kept = state_path(self.md).read_bytes()
        code, _, _ = self.run_cmd("sync", str(self.md), "--dry-run")
        self.assertEqual((code, state_path(self.md).read_bytes()), (EXIT_CONFLICT, kept))
        self.assertNotIn("pending", self.state())
        self.edit_local("Call the vendor, ours", "Call the vendor")
        self.drive.edit_in_ui("doc-1", "Call the vendor, theirs", "Call the vendor")
        self.conflict()
        for answer in (", theirs", ", ours"):  # the first is in sync, the second has a line to push
            self.md.write_text(self.BLOCK.sub(self.T2.format(answer) + "\n", self.text()), encoding="utf-8")
            kept = (state_path(self.md).read_bytes(), self.md.read_bytes(), self.drive.docs["doc-1"])
            code, out, _ = self.run_cmd("sync", str(self.md), "--dry-run")
            self.assertEqual((code, (state_path(self.md).read_bytes(), self.md.read_bytes(),
                                     self.drive.docs["doc-1"])), (EXIT_OK, kept))
            self.md.write_text(self.text().replace(self.T2.format(answer),
                                                   "<<<<<<< api-edited\nx\n=======\ny\n>>>>>>> hand-edited"),
                               encoding="utf-8")
        self.assertIn("+" + self.T2.format(", ours"), out)
        self.resolve(self.T2.format(", ours"))
        self.synced(self.T2.format(", ours"))

    def test_a_divider_left_from_the_markers_is_refused_and_a_heading_underline_is_not(self):
        self.conflict()
        text = self.text()
        self.md.write_text(text.replace("<<<<<<< api-edited\n", "").replace(">>>>>>> hand-edited\n", ""),
                           encoding="utf-8")
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn("holds a `=======` line the last sync's markers left; remove it first", err)
        self.assertNotIn("update", self.drive.calls)
        with redirect_stdout(io.StringIO()) as printed:
            main(["status", str(self.md), "--json", "--dry-run"], drive=lambda account, scope: self.drive)
        obj = json.loads(printed.getvalue())
        self.assertEqual((obj["markers"], obj["resolved"]), (0, False))
        self.assertIn("holds a `=======` line", obj["message"])
        self.md.write_text(self.text().replace("=======\n", "", 1), encoding="utf-8")  # both versions kept
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))

    def test_a_pending_beside_another_base_counts_for_nothing(self):
        # a script that does not know the key completes a sync and keeps it: the base moved, the key is stale
        self.conflict()
        state = self.state()
        state["local"] += "\nA line an older script synced\n"
        state_path(self.md).write_text(json.dumps(state), encoding="utf-8")
        self.assertIsNone(pending(state))

    def test_status_says_a_conflict_waits_and_a_pull_or_a_push_ends_it(self):
        def status(*more):
            with redirect_stdout(io.StringIO()) as printed:
                main(["status", str(self.md), "--json", *more], drive=lambda account, scope: self.drive)
            return json.loads(printed.getvalue())

        self.assertNotIn("markers", status())
        self.edit_local("a_snake_case word.", "a_snake_case word, ours.")
        self.drive.edit_in_ui("doc-1", "a_snake_case word.", "a_snake_case word, theirs.")
        self.conflict(places=2)
        for more in ((), ("--dry-run",)):
            obj = status(*more)
            self.assertEqual((obj["exit"], obj["markers"], obj["resolved"]), (EXIT_OK, 2, False))
            self.assertIn(f"2 conflicts marked in {self.md}: remove the markers, keeping the lines you want, and "
                          f"sync", obj["message"])
        self.md.write_text(self.BLOCK.sub(self.T2.format(", ours") + "\n", self.text(), count=1), encoding="utf-8")
        self.assertEqual((status()["markers"], status()["resolved"]), (1, False))  # the blocks in the file, counted
        self.resolve("Plain paragraph, rewritten after reading both.")
        obj = status()
        self.assertEqual((obj["markers"], obj["resolved"]), (0, True))
        self.assertIn(f"the conflict the last sync marked has no markers left: the next sync sends what {self.md} "
                      f"holds there to the Doc", obj["message"])
        code, _, _ = self.run_cmd("pull", str(self.md), "--force")
        self.assertEqual(code, EXIT_OK)
        self.assertNotIn("pending", self.state())
        self.assertNotIn("markers", status())
        self.assertIn(self.T2.format(", theirs") + "\n", self.text())
        # a push ends it as well, allowed once the Doc is back to what the state holds
        self.edit_local("Last synced: 2026-10-21", "Last synced: ours")
        self.drive.edit_in_ui("doc-1", "Last synced: 2026-10-21", "Last synced: theirs")
        code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, "pending" in self.state()), (EXIT_CONFLICT, True))
        self.resolve("Last synced: ours")
        self.drive.edit_in_ui("doc-1", "Last synced: theirs", "Last synced: 2026-10-21")
        code, _, err = self.run_cmd("push", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertNotIn("pending", self.state())
        self.assertIn("Last synced: ours", self.drive.docs["doc-1"])
        self.assertIn("in sync", self.run_cmd("sync", str(self.md))[1])

    def test_a_pending_of_another_shape_counts_for_nothing(self):
        self.conflict()
        self.resolve(self.T2.format(", ours"))
        waits = self.state()["pending"]
        for other in ("yes", {**waits, "steps": "x"}, {**waits, "steps": [["one"]]}, {"local": waits["local"]}):
            with self.subTest(other=other):
                state_path(self.md).write_text(json.dumps({**self.state(), "pending": other}), encoding="utf-8")
                code, _, _ = self.run_cmd("sync", str(self.md), "--dry-run")
                self.assertEqual(code, EXIT_CONFLICT)  # as before PT-070: the old base, the same conflict
        code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertEqual(self.state()["pending"], waits)  # written again by the sync that marked it again

    def test_the_converters_own_blank_line_is_never_a_conflict(self):
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001")
                           + "- [ ] T-004 right after the paragraph\n", encoding="utf-8")  # the tick: a whole replace
        self.run_cmd("sync", str(self.md))
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertNotEqual(state["snapshot"], state["local"])  # the Doc gained a blank line before T-004
        self.drive.edit_in_ui("doc-1", "a_snake_case word.", "a_snake_case word, edited in the Doc.")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn("pulled, nothing to push", out)
        self.assertIn("edited in the Doc.", self.md.read_text(encoding="utf-8"))
        self.edit_local("Last synced: 2026-10-21", "Last synced: 2026-10-22")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn("Last synced: 2026-10-22", self.drive.docs["doc-1"])

    def test_push_refuses_a_file_with_markers(self):
        markers = "<<<<<<< api-edited\nx\n=======\ny\n>>>>>>> hand-edited\n"
        self.md.write_text(self.md.read_text(encoding="utf-8") + markers, encoding="utf-8")
        code, _, err = self.run_cmd("push", str(self.md))
        self.assertEqual((code, self.drive.calls), (EXIT_CONFLICT, []))
        self.assertIn("holds conflict markers", err)

    def test_the_push_is_refused_when_the_doc_moves_during_the_sync(self):
        self.edit_local("- [ ] T-001", "- [x] T-001")
        drive = self.drive

        def version(doc_id):  # a UI edit lands between the export and the push, once; the version lags
            if "- [ ] T-002" in drive.docs[doc_id]:
                drive.docs[doc_id] = drive.docs[doc_id].replace("- [ ] T-002", "- [x] T-002")
            return 5

        drive.version = version
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_MOVED)
        self.assertIn("changed while syncing", err)
        self.assertNotIn("update", drive.calls)
        self.assertIn("- [x] T-001", self.md.read_text(encoding="utf-8"))  # written; the next sync pushes it


class OldState(_WithDoc):
    """A state file older rules wrote (PT-057): its two texts are normalized again when it is read, so a line the
    rules changed since, and nobody else, is on neither side a change."""

    TEXT = "# Plan\n\nBudget for R&D rises.\n\n- one\n- two\n"

    def setUp(self):
        super().setUp()
        self.md.write_text(self.TEXT, encoding="utf-8")
        self.run_cmd("init", str(self.md))
        self.drive.calls.clear()

    def state(self):
        return json.loads(state_path(self.md).read_text(encoding="utf-8"))

    def age(self, old="R&D", new="R\\&D", **more):
        """The state file as a script before PT-054 left it: no rules number, the export's `\\&` kept."""
        state = {k: v.replace(old, new) if k in ("local", "snapshot") else v for k, v in self.state().items()}
        del state["rules"]
        state_path(self.md).write_text(json.dumps({**state, **more}), encoding="utf-8")

    def test_init_writes_the_rules_number(self):
        self.assertEqual(self.state()["rules"], RULES)

    def test_a_line_only_the_rules_changed_is_no_conflict(self):
        self.age()
        self.md.write_text(self.TEXT.replace("rises", "rises fast"), encoding="utf-8")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_OK, err)  # without the refresh: both sides changed that line, a conflict
        self.assertIn("held both sides as an older md2gdoc normalized them, evening out the noise in Google's export "
                      "its own way (`rules` 0, now %d); normalized" % RULES,
                      err)
        self.assertIn("1 line other than stored", err)
        self.assertNotIn("<<<<<<<", self.md.read_text(encoding="utf-8"))
        self.assertIn("Budget for R&D rises fast.", self.drive.docs["doc-1"])
        self.assertEqual(self.drive.calls.count("update"), 0)  # by edits: the Doc's side read as unchanged
        state = self.state()
        self.assertEqual((state["rules"], state["local"]), (RULES, self.TEXT.replace("rises", "rises fast")))
        self.assertNotIn("refreshed", state)
        _, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(err, "")

    def test_in_sync_and_status_keep_the_refreshed_state_and_say_so_once(self):
        self.age()
        code, out, err = self.run_cmd("status", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("tasks.md: unchanged", out)
        self.assertIn("unchanged (version", out)
        self.assertIn("`rules` 0, now", err)
        self.assertEqual((self.state()["rules"], self.state()["local"]), (RULES, self.TEXT))
        self.assertEqual(self.run_cmd("status", str(self.md))[2], "")
        self.age()
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)
        self.assertIn("`rules` 0, now", err)
        self.assertEqual(self.state()["snapshot"], self.TEXT)

    def test_a_dry_run_says_it_and_leaves_the_state_file(self):
        self.age()
        before = state_path(self.md).read_bytes()
        for command in ("status", "sync", "push", "pull"):
            code, out, err = self.run_cmd(command, str(self.md), "--dry-run")
            self.assertEqual(code, EXIT_OK, command)
            self.assertIn("would normalize them again, 1 line ", err, command)
            self.assertEqual(state_path(self.md).read_bytes(), before, command)
        code, out, _ = self.run_cmd("status", str(self.md), "--dry-run", "--json")
        self.assertEqual(json.loads(out)["state_refreshed"], {"from": 0, "to": RULES, "lines": 1})

    def test_an_old_state_the_rules_leave_as_it_is_takes_the_number_unsaid(self):
        self.age("R&D", "R&D")
        code, out, err = self.run_cmd("status", str(self.md), "--json")
        self.assertNotIn("state_refreshed", json.loads(out))
        self.assertEqual(self.state()["rules"], RULES)

    def test_a_line_today_s_rules_wrote_is_not_normalized_twice(self):
        text = self.TEXT + "\nUse a \\\\* b here.\n"  # normalized once `a \* b`, twice `a * b`
        self.md.write_text(text, encoding="utf-8")
        self.run_cmd("push", str(self.md))
        self.age("R&D", "R&D")
        for command, said in (("status", "tasks.md: unchanged"), ("push", "nothing to push"), ("sync", "in sync")):
            code, out, err = self.run_cmd(command, str(self.md))
            self.assertEqual((code, err), (EXIT_OK, ""), command)
            self.assertIn(said, out)
        self.assertIn("a \\* b", self.state()["local"])

    def test_a_state_file_that_cannot_be_written_is_no_error(self):
        self.age()
        with patch("md2gdoc.save_state", side_effect=PermissionError("read-only")):
            code, out, err = self.run_cmd("status", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("`rules` 0, now", err)

    def test_the_warning_stands_beside_the_one_for_suggestions(self):
        self.age()
        self.drive.docs_api_enabled = False
        _, _, err = self.run_cmd("sync", str(self.md))
        self.assertIn("`rules` 0, now", err)
        self.assertIn("was not checked for pending suggestions", err)

    def test_a_state_file_of_newer_rules_is_refused(self):
        newer = md2gdoc.RULES_B + 1  # rules 2 is release B's own (PD-005, R2), so the next number is newer
        state_path(self.md).write_text(json.dumps({**self.state(), "rules": newer}), encoding="utf-8")
        for command in ("status", "sync", "push", "pull"):
            with self.assertRaises(SystemExit) as e:
                self.run_cmd(command, str(self.md))
            self.assertIn("written by a newer md2gdoc (rules %d; this one has %d)" % (newer, md2gdoc.RULES_B),
                          str(e.exception))
        self.assertEqual(self.drive.calls, [])

    def test_a_state_file_that_is_not_one_is_refused(self):
        whole = self.state()
        for text, said in (("{\"doc_id\": \"doc-1\", ", "is not JSON"), ("[]", "no doc_id, link"),
                           (json.dumps({k: v for k, v in whole.items() if k != "snapshot"}), "(no snapshot of"),
                           (json.dumps({**whole, "local": None}), "(no local of"),
                           (json.dumps({**whole, "rules": "1"}), "(no rules of"),
                           (json.dumps({**whole, "rules": -3}), "(no rules of")):
            state_path(self.md).write_text(text, encoding="utf-8")
            with self.assertRaises(SystemExit) as e:
                self.run_cmd("sync", str(self.md))
            self.assertIn(said, str(e.exception))
            self.assertIn("restore it from git", str(e.exception))
        self.assertEqual(self.drive.calls, [])


class FileSide(_WithDoc):
    """PT-034: a Doc-only change leaves the file's form and its HTML comment; a file-only change pushes its hunks
    alone; a resolved `[-]` line survives the Doc's `[ ]`."""

    text = ("# Plan\n\n<!-- Only people write this file.\n     Entries run to the next dated line. -->\n\n"
            "Also:\n- [ ] T-001 First\n- [-] T-002 Resolved, kept\n- [ ] T-003 Third\n\nNotes\n")

    def setUp(self):
        super().setUp()
        self.md.write_text(self.text, encoding="utf-8")
        self.run_cmd("init", str(self.md))
        self.drive.calls.clear()

    def test_the_doc_never_holds_the_comment_and_the_state_keeps_both_forms(self):
        self.assertNotIn("<!--", self.drive.docs["doc-1"])
        self.assertIn("- [ ] T-002", self.drive.docs["doc-1"])
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual(state["local"], self.text)
        self.assertEqual(state["snapshot"], "# Plan\n\nAlso:\n\n- [ ] T-001 First\n- [ ] T-002 Resolved, kept\n"
                                            "- [ ] T-003 Third\n\nNotes\n")

    def test_a_doc_only_change_keeps_the_comment_the_shape_and_the_resolved_line(self):
        self.drive.edit_in_ui("doc-1", "- [ ] T-003 Third", "- [x] T-003 Third")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn("pulled, nothing to push", out)
        self.assertEqual(self.md.read_text(encoding="utf-8"), self.text.replace("[ ] T-003", "[x] T-003"))
        self.assertEqual(self.drive.calls, ["export", "get_doc", "export"])
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)

    def test_a_doc_only_change_keeps_a_lazy_continuation_line_as_written(self):
        text = self.text.replace("T-003 Third\n", "T-003 Third\nlazily continued\n")
        self.md.write_text(text, encoding="utf-8")
        self.run_cmd("sync", str(self.md))  # pushes the line; the fake, like Google, indents it in the Doc
        self.assertIn("\n  lazily continued\n", self.drive.docs["doc-1"])
        self.drive.edit_in_ui("doc-1", "Notes", "Notes, edited")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertEqual(self.md.read_text(encoding="utf-8"), text.replace("Notes", "Notes, edited"))

    def test_a_pull_keeps_the_comment_and_the_shape_unless_forced(self):
        self.drive.edit_in_ui("doc-1", "Notes", "Notes, edited")
        code, out, _ = self.run_cmd("pull", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(self.md.read_text(encoding="utf-8"), self.text.replace("Notes", "Notes, edited"))
        code, _, _ = self.run_cmd("pull", str(self.md), "--force")  # on an unchanged file too
        self.assertEqual(code, EXIT_OK)
        self.assertNotIn("<!--", self.md.read_text(encoding="utf-8"))  # the Doc's text as it is, as asked
        self.assertIn("Also:\n\n- [ ] T-001", self.md.read_text(encoding="utf-8"))

    def test_a_file_only_change_pushes_its_hunks_and_not_the_files_shape(self):
        self.md.write_text(self.text.replace("T-001 First", "T-001 First, reworded"), encoding="utf-8")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn(" edits", out)  # the edit path, not the whole replace
        self.assertEqual(self.drive.docs["doc-1"], "# Plan\n\nAlso:\n\n- [ ] T-001 First, reworded\n"
                                                   "- [ ] T-002 Resolved, kept\n- [ ] T-003 Third\n\nNotes\n")
        self.assertIn("<!--", self.md.read_text(encoding="utf-8"))

    def test_both_sides_changed_merges_in_the_files_form(self):
        self.md.write_text(self.text.replace("T-001 First", "T-001 First, reworded"), encoding="utf-8")
        self.drive.edit_in_ui("doc-1", "- [ ] T-003 Third", "- [x] T-003 Third")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        text = self.md.read_text(encoding="utf-8")
        self.assertEqual(text, self.text.replace("T-001 First", "T-001 First, reworded").replace("[ ] T-003",
                                                                                                "[x] T-003"))
        self.assertIn("- [ ] T-001 First, reworded\n- [ ] T-002 Resolved, kept\n- [x] T-003 Third",
                      self.drive.docs["doc-1"])
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual(state["local"], text)

    def test_a_comment_only_edit_writes_nothing_to_the_doc(self):
        self.md.write_text(self.text.replace("Only people", "Only humans"), encoding="utf-8")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn("pulled, nothing to push", out)
        self.assertNotIn("batch_update", self.drive.calls)
        self.assertNotIn("update", self.drive.calls)
        self.assertEqual(json.loads(state_path(self.md).read_text(encoding="utf-8"))["local"],
                         self.text.replace("Only people", "Only humans"))


class Footer(_WithDoc):
    """The footer (PT-031, PT-034): on by default at the end of both sides, never a change, off with --no-footer."""

    footer = True

    def lines(self, text):
        footer = split_footer(text)[1]
        return footer and [footer[0], footer[1].strip("`"), footer[2]]  # the fake keeps no markup on an inserted line

    def test_init_writes_the_footer_to_both_sides(self):
        code, out, err = self.run_cmd("init", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        text = self.md.read_text(encoding="utf-8")
        footer = self.lines(text)
        self.assertEqual(len(footer), 3)
        self.assertTrue(footer[0].startswith(FOOTER_MARK + "20"))
        self.assertEqual(footer[1], self.md.as_posix())  # no repository root above the temp folder
        self.assertEqual(footer[2], "https://docs.google.com/document/d/doc-1/edit")
        items = "".join(f"* {line}\n" for line in split_footer(text)[1])
        self.assertEqual(text, split_footer(text)[0] + "\n" + FOOTER_LABEL_OLD + "\n\n" + items)  # rules 1's label
        self.assertEqual(split_footer(text)[1][1], f"`{footer[1]}`")
        self.assertEqual(self.lines(self.drive.docs["doc-1"]), footer)
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertNotIn("footer", state)
        self.assertNotIn(FOOTER_MARK, state["local"] + state["snapshot"])
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)

    def test_init_writes_the_docs_footer_by_edits_not_a_whole_replace(self):
        code, out, err = self.run_cmd("init", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn("batch_update", self.drive.calls)
        self.assertNotIn("update", self.drive.calls)

    def test_a_sync_refreshes_the_written_sides_time_and_a_missing_footer_comes_back(self):
        self.run_cmd("init", str(self.md))
        before = self.lines(self.md.read_text(encoding="utf-8"))
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        self.drive.calls.clear()
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, self.drive.calls), (EXIT_OK, ["export", "get_doc", "export"]))  # the Doc is not written
        after = self.lines(self.md.read_text(encoding="utf-8"))
        self.assertEqual((after[1], after[2]), (before[1], before[2]))
        self.assertEqual(self.lines(self.drive.docs["doc-1"]), before)
        body, _ = split_footer(self.md.read_text(encoding="utf-8"))
        self.md.write_text(body, encoding="utf-8")  # someone deletes the file's footer
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(self.lines(self.md.read_text(encoding="utf-8")), before)  # the Doc's, no new time

    def test_push_and_pull_carry_the_footer_too(self):
        self.run_cmd("init", str(self.md))
        before = self.lines(self.md.read_text(encoding="utf-8"))
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001"), encoding="utf-8")
        code, out, _ = self.run_cmd("push", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(self.lines(self.drive.docs["doc-1"])[1:], before[1:])
        self.assertIn("- [x] T-001", self.drive.docs["doc-1"])
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        code, out, _ = self.run_cmd("pull", str(self.md))
        self.assertEqual(code, EXIT_OK)
        text = self.md.read_text(encoding="utf-8")
        self.assertIn("- [x] T-002", text)
        self.assertEqual(self.lines(text)[1:], before[1:])
        self.assertEqual(split_footer(text)[0], split_footer(normalize(text))[0])
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)

    def test_the_files_time_moves_with_a_doc_only_change_and_the_docs_does_not(self):
        times = iter(["10:00am", "10:01am", "10:02am", "10:03am"])

        def stamp(md, link):
            return [FOOTER_MARK + "2026-10-30 " + next(times) + " UTC", f"`{md.as_posix()}`", link]

        with patch("md2gdoc.footer_now", stamp):
            self.run_cmd("init", str(self.md))
            self.assertEqual(self.lines(self.drive.docs["doc-1"])[0], FOOTER_MARK + "2026-10-30 10:00am UTC")
            self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
            self.run_cmd("sync", str(self.md))
            self.assertEqual(self.lines(self.md.read_text(encoding="utf-8"))[0], FOOTER_MARK + "2026-10-30 10:01am UTC")
            self.assertEqual(self.lines(self.drive.docs["doc-1"])[0], FOOTER_MARK + "2026-10-30 10:00am UTC")
            self.md.write_text(self.md.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001"),
                               encoding="utf-8")
            self.run_cmd("sync", str(self.md))
            self.assertEqual(self.lines(self.drive.docs["doc-1"])[0], FOOTER_MARK + "2026-10-30 10:02am UTC")
            self.assertEqual(self.lines(self.md.read_text(encoding="utf-8"))[0], FOOTER_MARK + "2026-10-30 10:02am UTC")

    def test_a_list_item_appended_after_the_footer_joins_the_list_without_the_footers_blank(self):
        self.md.write_text("# T\n\n- [ ] T-001 one\n- [ ] T-002 two\n", encoding="utf-8")
        self.run_cmd("init", str(self.md))
        self.md.write_text(self.md.read_text(encoding="utf-8") + "- [ ] T-003 appended by a tool\n", encoding="utf-8")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        body, footer = split_footer(self.md.read_text(encoding="utf-8"))
        self.assertEqual(body, "# T\n\n- [ ] T-001 one\n- [ ] T-002 two\n- [ ] T-003 appended by a tool\n")
        self.assertIn("T-002 two\n- [ ] T-003 appended by a tool\n", self.drive.docs["doc-1"])

    def test_a_footer_after_a_list_stays_its_own_list_under_its_label(self):
        footer = [FOOTER_MARK + "2026-11-12 03:51pm PST", "`a.md`", "https://docs.google.com/document/d/x/edit"]
        body = "# T\n\n- [ ] T-001 one\n- [ ] T-002 two\n"
        text = with_footer(body, footer)
        self.assertIn("T-002 two\n\n## " + FOOTER_LABEL + "\n\n* " + FOOTER_MARK, text)
        self.assertEqual(split_footer(text), (body, footer))
        self.assertEqual(split_footer(text + "- [ ] T-003 appended\n"), (body + "- [ ] T-003 appended\n", footer))
        self.assertEqual(split_footer(body + "\n- " + "\n- ".join(footer) + "\n")[1], None)  # no label, no footer
        bold = text.replace(FOOTER_LABEL, "**" + FOOTER_LABEL + "**")  # the label bolded in the Doc
        self.assertEqual(split_footer(bold), (body, footer))

    def test_three_bare_footer_lines_as_before_pt_047_are_the_files_own_text(self):
        # PD-005, R8: the footer is the label and three bullet items; three bare lines are body since release A,
        # where 0.1.0 read them as a footer of before PT-047 and wrote them again as the list
        self.run_cmd("init", str(self.md))
        body, footer = split_footer(self.md.read_text(encoding="utf-8"))
        bare = body + "\n" + "\n\n".join(footer) + "\n"
        self.md.write_text(bare, encoding="utf-8")
        self.assertEqual(split_footer(bare), (bare, None))
        self.assertEqual(split_footer(bare, "doc-1"), (bare, None))  # with the Doc's own link too
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_OK)
        text = self.md.read_text(encoding="utf-8")
        self.assertEqual(split_footer(text)[0], bare)  # the three lines stay, as text; the footer is under them
        self.assertEqual(text, with_footer(split_footer(text)[0], split_footer(text)[1]))
        self.assertEqual(text.count(FOOTER_MARK), 2)

    def test_a_doc_that_holds_three_bare_footer_lines_has_changed(self):
        # as a Doc synced before PT-047: its three bare lines are body (R8), so the Doc reads as changed
        self.run_cmd("init", str(self.md))
        body, footer = split_footer(self.drive.docs["doc-1"])
        self.drive.docs["doc-1"] = body + "\n" + "\n\n".join(footer) + "\n"
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("Call the", "Phone the"), encoding="utf-8")
        code, out, err = self.run_cmd("push", str(self.md))
        self.assertEqual((code, out), (EXIT_MOVED, ""))
        self.assertIn("push refused: the Doc changed since the last sync", err)

    def test_a_line_appended_after_the_footer_is_body_and_the_footer_moves_back_to_the_end(self):
        self.run_cmd("init", str(self.md))
        self.md.write_text(self.md.read_text(encoding="utf-8") + "- [ ] T-009 appended by a tool\n", encoding="utf-8")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        text = self.md.read_text(encoding="utf-8")
        body, footer = split_footer(text)
        self.assertTrue(body.endswith("word.\n\n- [ ] T-009 appended by a tool\n"))  # a list after a paragraph
        self.assertEqual(text, with_footer(body, footer))
        self.assertEqual(text.count(FOOTER_MARK), 1)
        self.assertEqual(self.drive.docs["doc-1"].count(FOOTER_MARK), 1)
        self.assertIn("- [ ] T-009 appended by a tool", self.drive.docs["doc-1"])
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)

    def test_no_footer_is_remembered_even_when_nothing_else_is_written(self):
        self.run_cmd("init", str(self.md))
        code, out, _ = self.run_cmd("push", str(self.md), "--no-footer")
        self.assertIn("nothing to push", out)
        self.assertFalse(json.loads(state_path(self.md).read_text(encoding="utf-8"))["footer"])
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIsNone(self.lines(self.md.read_text(encoding="utf-8")))
        self.assertIsNotNone(self.lines(self.drive.docs["doc-1"]))  # the Doc loses it with its next write for a change
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001"), encoding="utf-8")
        self.run_cmd("sync", str(self.md))
        self.assertIsNone(self.lines(self.drive.docs["doc-1"]))

    def test_a_file_name_with_spaces_has_one_footer_on_each_side(self):
        md = Path(self.tmp.name) / "My Notes.md"
        md.write_text(self.md.read_text(encoding="utf-8"), encoding="utf-8")
        self.run_cmd("init", str(md))
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        code, out, err = self.run_cmd("sync", str(md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertEqual(md.read_text(encoding="utf-8").count(FOOTER_MARK), 1)
        self.assertEqual(self.drive.docs["doc-1"].count(FOOTER_MARK), 1)
        self.assertEqual(self.lines(md.read_text(encoding="utf-8"))[1], md.as_posix())
        code, out, _ = self.run_cmd("sync", str(md))
        self.assertIn("in sync", out)

    def test_an_attached_doc_is_not_written_for_the_footer(self):
        doc_id = self.drive.make_by_hand(self.md.read_text(encoding="utf-8"))
        new = Path(self.tmp.name) / "hand.md"
        self.run_cmd("init", str(new), "--doc", doc_id)
        self.assertEqual(len(self.lines(new.read_text(encoding="utf-8"))), 3)
        self.assertIsNone(self.lines(self.drive.docs[doc_id]))
        self.drive.calls.clear()
        code, out, _ = self.run_cmd("sync", str(new))
        self.assertEqual((code, self.drive.calls), (EXIT_OK, ["export", "get_doc", "export"]))  # a settled read
        self.assertIn("in sync", out)
        new.write_text(new.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001"), encoding="utf-8")
        self.run_cmd("sync", str(new))
        self.assertEqual(len(self.lines(self.drive.docs[doc_id])), 3)  # the first push for a change brings it

    def test_no_footer_turns_it_off_and_the_state_remembers(self):
        self.run_cmd("init", str(self.md), "--no-footer")
        self.assertIsNone(self.lines(self.md.read_text(encoding="utf-8")))
        self.assertIsNone(self.lines(self.drive.docs["doc-1"]))
        self.assertFalse(json.loads(state_path(self.md).read_text(encoding="utf-8"))["footer"])
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        self.run_cmd("sync", str(self.md))
        self.assertIsNone(self.lines(self.md.read_text(encoding="utf-8")))

    def test_no_footer_later_removes_it_from_both_sides(self):
        self.run_cmd("init", str(self.md))
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001"), encoding="utf-8")
        code, out, _ = self.run_cmd("sync", str(self.md), "--no-footer")
        self.assertEqual(code, EXIT_OK)
        self.assertIsNone(self.lines(self.md.read_text(encoding="utf-8")))
        self.assertIsNone(self.lines(self.drive.docs["doc-1"]))
        self.assertIn("- [x] T-001", self.drive.docs["doc-1"])


class _Group(_WithDoc):
    """Two files for one Doc: the task list as the lead file, and notes.md beside it."""

    NOTES = "# Notes\n\n- [ ] N-001 Write the plan\n- [ ] N-002 Review it\n\nClosing paragraph.\n"
    MARK = FILE_MARK + "`notes.md`"

    def setUp(self):
        super().setUp()
        self.notes = Path(self.tmp.name) / "notes.md"
        self.notes.write_text(self.NOTES, encoding="utf-8")
        self.tasks = self.md.read_text(encoding="utf-8")

    def init(self):
        code, out, err = self.run_cmd("init", str(self.md), str(self.notes))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.drive.calls.clear()

    def state(self):
        return json.loads(state_path(self.md).read_text(encoding="utf-8"))

    def edit(self, path, old, new):
        path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


class Group(_Group):
    """A file group (PT-044, PD-003): several files in one Doc, the lead file's text first and each other file's
    under its file mark; one merge on the joined text, split back into the files."""

    def test_init_joins_the_files_under_a_file_mark_and_writes_one_state_file(self):
        code, out, _ = self.run_cmd("init", str(self.md), str(self.notes), "--dry-run")
        self.assertIn(f"from {self.md}, {self.notes} ", out)
        self.assertEqual(self.drive.calls, [])
        self.init()
        joined = self.tasks + "\n" + self.MARK + "\n\n" + self.NOTES
        self.assertEqual(self.drive.docs["doc-1"], push_form(joined))
        state = self.state()
        self.assertEqual((state["files"], state["local"], state["snapshot"]), (["notes.md"], joined, joined))
        self.assertFalse(state_path(self.notes).exists())
        self.assertEqual((self.md.read_text(encoding="utf-8"), self.notes.read_text(encoding="utf-8")),
                         (self.tasks, self.NOTES))  # the files never hold a mark
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertIn(f"in sync: neither {self.md}'s file group nor the Doc", out)
        code, out, _ = self.run_cmd("status", str(self.md))
        self.assertIn(f"{self.md}'s file group: unchanged", out)

    def test_a_change_on_each_side_reaches_the_other_and_only_the_changed_file_is_written(self):
        self.init()
        self.edit(self.md, "Call the vendor", "Phone the vendor")
        self.drive.edit_in_ui("doc-1", "N-002 Review it", "N-002 Review it twice")
        self.drive.edit_in_ui("doc-1", "Closing paragraph.", "Closing paragraph.\n\nTyped at the end of the Doc.")
        code, out, err = self.run_cmd("sync", str(self.md), "--json")
        obj = json.loads(out)
        self.assertEqual((code, obj["reason"], obj["written"], obj["pushed"]), (EXIT_OK, "synced", True, True))
        self.assertEqual(obj["files"], [str(self.md), str(self.notes)])
        self.assertEqual(self.md.read_text(encoding="utf-8"), self.tasks.replace("Call the", "Phone the"))
        self.assertEqual(self.notes.read_text(encoding="utf-8"),
                         self.NOTES.replace("Review it", "Review it twice") + "\nTyped at the end of the Doc.\n")
        self.assertIn("Phone the vendor", self.drive.docs["doc-1"])
        self.assertEqual([name for _, name in marks(self.drive.docs["doc-1"])], ["notes.md"])
        stamp = self.md.stat().st_mtime_ns
        self.drive.edit_in_ui("doc-1", "N-001 Write the plan", "N-001 Draft the plan")
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertIn("pulled, nothing to push", out)
        self.assertIn("N-001 Draft the plan", self.notes.read_text(encoding="utf-8"))
        self.assertEqual(self.md.stat().st_mtime_ns, stamp)  # a file whose text did not change is not written

    def test_text_typed_above_the_mark_is_the_file_befores_and_below_it_the_marked_files(self):
        self.init()
        self.drive.edit_in_ui("doc-1", self.MARK, "Typed above the mark.\n\n" + self.MARK + "\n\nTyped below it.")
        code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertTrue(self.md.read_text(encoding="utf-8").endswith("a_snake_case word.\n\nTyped above the mark.\n"))
        self.assertTrue(self.notes.read_text(encoding="utf-8").startswith("Typed below it.\n\n# Notes\n"))

    def test_a_conflict_is_marked_in_the_file_whose_line_it_is(self):
        self.init()
        self.edit(self.notes, "Review it", "Review it, ours")
        self.drive.edit_in_ui("doc-1", "Review it", "Review it, theirs")
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn(f"wrote both versions to {self.md}'s file group", err)
        self.assertIn("<<<<<<< api-edited\n- [ ] N-002 Review it, ours\n=======\n- [ ] N-002 Review it, theirs\n",
                      self.notes.read_text(encoding="utf-8"))
        self.assertEqual(self.md.read_text(encoding="utf-8"), self.tasks)
        self.assertNotIn("update", self.drive.calls)
        code, _, err = self.run_cmd("push", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn(f"{self.md}'s file group holds conflict markers", err)

    def test_a_conflict_resolved_in_a_file_of_the_group_is_pushed_at_the_next_sync(self):
        self.init()
        self.edit(self.notes, "Review it", "Review it, ours")
        self.drive.edit_in_ui("doc-1", "Review it", "Review it, theirs")
        self.drive.edit_in_ui("doc-1", "Last synced: 2026-10-21", "Last synced: 2026-12-04")
        code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn("- [ ] N-002 Review it, theirs", self.state()["pending"]["local"])
        self.assertIn("Last synced: 2026-12-04", self.md.read_text(encoding="utf-8"))
        # the lead file restored, the other file answered: the Doc's change is put back in the one it was taken from
        self.md.write_text(self.tasks, encoding="utf-8")
        self.notes.write_text(self.NOTES.replace("Review it", "Review it, ours and theirs"), encoding="utf-8")
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn("- [ ] N-002 Review it, ours and theirs\n", self.drive.docs["doc-1"])
        self.assertIn("Last synced: 2026-12-04", self.md.read_text(encoding="utf-8"))
        self.assertIn("Last synced: 2026-12-04", self.drive.docs["doc-1"])
        self.assertNotIn("pending", self.state())
        self.assertIn("in sync", self.run_cmd("sync", str(self.md))[1])

    def test_a_mark_changed_in_the_doc_refuses_pull_and_sync_and_writes_nothing(self):
        self.init()
        state = self.state()
        for old, new, said in ((self.MARK + "\n\n", "", "missing `notes.md`"),
                               (self.MARK, FILE_MARK + "`other.md`", "missing `notes.md`; unknown `other.md`"),
                               (self.MARK, self.MARK + "\n\n" + self.MARK, "twice `notes.md`")):
            doc = self.drive.docs["doc-1"]
            self.drive.edit_in_ui("doc-1", old, new)
            self.drive.edit_in_ui("doc-1", "N-001 Write", "N-001 Rewrite")
            for command in ("sync", "pull"):
                code, out, err = self.run_cmd(command, str(self.md), "--json")
                obj = json.loads(out)
                self.assertEqual((code, obj["reason"]), (EXIT_MOVED, "refused_marks"), (command, said))
                self.assertIn(f"{command} refused: the Doc's file marks changed ({said})", obj["message"])
            self.assertEqual((self.md.read_text(encoding="utf-8"), self.notes.read_text(encoding="utf-8")),
                             (self.tasks, self.NOTES))
            self.assertEqual(self.state(), state)
            self.drive.docs["doc-1"] = doc
        code, out, _ = self.run_cmd("sync", str(self.md))  # the marks put back: the sync runs again
        self.assertIn("in sync", out)

    def test_a_mark_that_lost_its_span_in_the_doc_still_splits_and_the_span_goes_back(self):
        self.init()
        self.drive.edit_in_ui("doc-1", self.MARK, FILE_MARK + "notes.md")
        self.drive.edit_in_ui("doc-1", "N-001 Write", "N-001 Rewrite")
        code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(self.notes.read_text(encoding="utf-8"), self.NOTES.replace("N-001 Write", "N-001 Rewrite"))
        self.assertEqual(self.md.read_text(encoding="utf-8"), self.tasks)
        code, _, _ = self.run_cmd("sync", str(self.md))  # the file side's mark has its span, so it is pushed back
        self.assertEqual(code, EXIT_OK)
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)

    def test_a_file_that_would_swallow_or_fake_a_mark_is_refused_by_name(self):
        for text, said in (("# Notes\n\n```\nnever closed\n", "opens a fenced block it never closes"),
                           ("# Notes\n\n<!-- never closed\n", "opens an HTML comment it never closes"),
                           ("# Notes\n\n" + FILE_MARK + "x.md\n", "holds a line that starts with"),
                           ("# Notes\n\n   " + FILE_MARK + "x.md\n", "holds a line that starts with"),
                           ("# Notes\n\n " + FILE_MARK + "x.md\n", "holds a line that starts with"),
                           ("# Notes\n\n\t" + FILE_MARK + "x.md\n", "holds a line that starts with"),
                           ("# Notes\n\nmd2gdoc file&#58; x.md\n", "holds a line that starts with"),
                           ("# Notes\n\nmd2gdoc&#32;file: x.md\n", "holds a line that starts with"),
                           ("# Notes\n\n```\n" + FILE_MARK + "x.md\n```\n", "holds a line that starts with"),
                           ("# Notes\n\n   ```\nthree spaces in\n", "opens a fenced block it never closes"),
                           ("- item\n    " + FILE_MARK + "x.md\n", "holds a line that starts with")):
            self.notes.write_text(text, encoding="utf-8")
            with self.assertRaises(SystemExit) as e:
                self.run_cmd("init", str(self.md), str(self.notes))
            self.assertIn(f"{self.notes} {said}", str(e.exception))
        self.assertEqual(self.drive.calls, [])
        self.assertFalse(state_path(self.md).exists())
        self.notes.write_text("# Notes\n\n```\nclosed\n```\n\n<!-- closed -->\n", encoding="utf-8")
        code, _, _ = self.run_cmd("init", str(self.md), str(self.notes))  # closed, both are a file's own business
        self.assertEqual((code, self.state()["files"]), (EXIT_OK, ["notes.md"]))

    def test_a_mark_the_join_check_did_not_foresee_is_named_at_the_push_that_made_it(self):
        self.notes.write_text("# Notes\n\n@@ x.md\n", encoding="utf-8")
        real = self.drive.export
        self.drive.export = lambda doc_id: real(doc_id).replace("@@ ", FILE_MARK)  # the converter's doing
        code, _, err = self.run_cmd("init", str(self.md), str(self.notes))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("the Doc came back with other file marks than the group's (unknown `x.md`)", err)

    def test_init_refuses_a_file_named_twice_a_missing_one_and_one_with_a_doc_of_its_own(self):
        for more, said in (((str(self.notes), str(self.notes)), "is named twice"),
                           ((str(self.md),), "is named twice"),
                           ((str(Path(self.tmp.name) / "none.md"),), "is not a file")):
            with self.assertRaises(SystemExit) as e:
                self.run_cmd("init", str(self.md), *more)
            self.assertIn(said, str(e.exception))
        self.run_cmd("init", str(self.notes))
        with self.assertRaises(SystemExit) as e:
            self.run_cmd("init", str(self.md), str(self.notes))
        self.assertIn("so a Doc of its own", str(e.exception))
        self.assertFalse(state_path(self.md).exists())

    def test_a_file_of_a_group_named_in_place_of_its_lead_file_is_sent_to_the_lead_file(self):
        self.init()
        for command in ("sync", "status", "push", "pull"):
            with self.assertRaises(SystemExit) as e:
                self.run_cmd(command, str(self.notes))
            self.assertIn(f"{self.notes} is in {self.md}'s file group; name {self.md}", str(e.exception))
        other = Path(self.tmp.name) / "other.md"
        other.write_text("# Other\n", encoding="utf-8")
        for argv in ((str(self.notes),), (str(other), str(self.notes))):  # as a lead file, or in a second group
            with self.assertRaises(SystemExit) as e:
                self.run_cmd("init", *argv)
            self.assertIn(f"{self.notes} is already in {self.md}'s file group", str(e.exception))
        self.assertEqual(self.drive.calls, [])
        self.assertFalse(state_path(self.notes).exists() or state_path(other).exists())

    def test_a_files_list_edited_into_a_bad_one_is_refused_before_anything_is_read(self):
        self.init()
        state = self.state()
        for files, said in ((["notes.md", "notes.md"], "'notes.md', which is named twice"),
                            (["notes.md", "tasks.md"], "'tasks.md', which is named twice"),
                            (["no`tes.md"], "has a backtick"), ([""], "is not a path")):
            state_path(self.md).write_text(json.dumps({**state, "files": files}), encoding="utf-8")
            with self.assertRaises(SystemExit) as e:
                self.run_cmd("sync", str(self.md))
            self.assertIn(said, str(e.exception))
        self.assertEqual(self.drive.calls, [])

    def test_a_line_that_becomes_a_mark_once_its_escape_is_dropped_is_refused_too(self):
        self.notes.write_text("# Notes\n\nmd2gdoc file\\: x.md\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as e:
            self.run_cmd("init", str(self.md), str(self.notes))
        self.assertIn(f"{self.notes} holds a line that starts with", str(e.exception))

    def test_marks_in_another_order_refuse_and_a_mark_moved_hands_its_lines_to_the_file_beside_it(self):
        third = Path(self.tmp.name) / "third.md"
        third.write_text("Third file.\n", encoding="utf-8")
        self.run_cmd("init", str(self.md), str(self.notes), str(third))
        doc = self.drive.docs["doc-1"]
        mark3 = FILE_MARK + "`third.md`"
        self.drive.docs["doc-1"] = doc.replace(self.MARK, "@").replace(mark3, self.MARK).replace("@", mark3)
        code, out, _ = self.run_cmd("sync", str(self.md), "--json")
        self.assertEqual((code, json.loads(out)["reason"]), (EXIT_MOVED, "refused_marks"))
        self.assertIn("in another order: `third.md`, `notes.md`", json.loads(out)["message"])
        self.drive.docs["doc-1"] = doc.replace("\n\n" + mark3, "").replace("- [ ] N-002", mark3 + "\n\n- [ ] N-002")
        code, _, _ = self.run_cmd("sync", str(self.md))  # the mark moved up: the lines it passed are third.md's now
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(self.notes.read_text(encoding="utf-8"), "# Notes\n\n- [ ] N-001 Write the plan\n")
        self.assertEqual(third.read_text(encoding="utf-8"),
                         "- [ ] N-002 Review it\n\nClosing paragraph.\n\nThird file.\n")

    def test_a_files_edit_the_doc_has_not_seen_refuses_a_pull_and_a_sync_it_cannot_split(self):
        third = Path(self.tmp.name) / "third.md"
        third.write_text("Third file.\n", encoding="utf-8")
        self.run_cmd("init", str(self.md), str(self.notes), str(third))
        state = self.state()
        state_path(self.md).write_text(json.dumps({**state, "files": ["third.md"]}), encoding="utf-8")
        self.drive.edit_in_ui("doc-1", "N-001 Write", "N-001 Rewrite")  # inside the file just taken out
        for argv in (("sync", "--dry-run"), ("sync",), ("pull", "--force")):
            code, out, _ = self.run_cmd(argv[0], str(self.md), *argv[1:], "--json")
            obj = json.loads(out)
            self.assertEqual((code, obj["reason"]), (EXIT_MOVED, "refused_marks"), argv)
            self.assertIn("the text to write has other file marks than `files`", obj["message"])
        self.assertEqual(self.notes.read_text(encoding="utf-8"), self.NOTES)
        self.assertIn("N-001 Rewrite", self.drive.docs["doc-1"])
        state_path(self.md).write_text(json.dumps(state), encoding="utf-8")  # the edit undone: the sync runs
        code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("N-001 Rewrite", self.notes.read_text(encoding="utf-8"))

    def test_a_file_in_a_folder_below_is_listed_and_marked_by_its_path_from_the_lead_file(self):
        sub = Path(self.tmp.name) / "docs"
        sub.mkdir()
        deep = sub / "deep.md"
        deep.write_text("Deep text.\n", encoding="utf-8")
        code, _, _ = self.run_cmd("init", str(self.md), str(deep))
        self.assertEqual((code, self.state()["files"]), (EXIT_OK, ["docs/deep.md"]))
        self.assertIn(FILE_MARK + "`docs/deep.md`\n\nDeep text.", self.drive.docs["doc-1"])
        self.drive.edit_in_ui("doc-1", "Deep text.", "Deeper text.")
        self.run_cmd("sync", str(self.md))
        self.assertEqual(deep.read_text(encoding="utf-8"), "Deeper text.\n")

    def test_a_file_added_to_or_taken_from_the_state_files_list_is_carried_by_the_next_sync(self):
        self.init()
        third = Path(self.tmp.name) / "third.md"
        third.write_text("Third file.\n", encoding="utf-8")
        state = self.state()
        state["files"].append("third.md")
        state_path(self.md).write_text(json.dumps(state), encoding="utf-8")
        code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertEqual([name for _, name in marks(self.drive.docs["doc-1"])], ["notes.md", "third.md"])
        self.assertTrue(self.drive.docs["doc-1"].rstrip("\n").endswith("Third file."))
        state = self.state()
        state["files"].remove("notes.md")
        state_path(self.md).write_text(json.dumps(state), encoding="utf-8")
        code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertEqual([name for _, name in marks(self.drive.docs["doc-1"])], ["third.md"])
        self.assertNotIn("N-001", self.drive.docs["doc-1"])
        self.assertEqual(self.notes.read_text(encoding="utf-8"), self.NOTES)  # the file stays; the Doc lets it go

    def test_init_doc_writes_each_file_from_its_part_of_the_doc_and_refuses_other_marks(self):
        doc_id = self.drive.make_by_hand(self.tasks + "\n" + self.MARK + "\n\n" + self.NOTES)
        a, b = Path(self.tmp.name) / "a.md", Path(self.tmp.name) / "b.md"
        code, out, _ = self.run_cmd("init", str(a), str(b), "--doc", doc_id, "--json")
        obj = json.loads(out)
        self.assertEqual((code, obj["reason"]), (EXIT_MOVED, "refused_marks"))
        self.assertIn("init refused: the Doc's file marks are not the files named (missing `b.md`; unknown "
                      "`notes.md`)", obj["message"])
        self.assertFalse(a.exists() or b.exists() or state_path(a).exists())
        self.notes.unlink()
        code, _, err = self.run_cmd("init", str(a), str(self.notes), "--doc", doc_id)
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertEqual((a.read_text(encoding="utf-8"), self.notes.read_text(encoding="utf-8")),
                         (normalize(self.tasks), self.NOTES))
        self.assertEqual(json.loads(state_path(a).read_text(encoding="utf-8"))["files"], ["notes.md"])
        code, out, _ = self.run_cmd("sync", str(a))
        self.assertIn("in sync", out)

    def test_split_group_reads_the_marks_and_names_how_they_differ(self):
        text = "lead\n\n" + FILE_MARK + "`b.md`\n\nb text\n\n" + FILE_MARK + "c.md\n"
        self.assertEqual(split_group(text, ["b.md", "c.md"]), ["lead\n", "b text\n", ""])
        self.assertEqual(split_group("\nlead\n", []), ["\nlead\n"])
        for names, said in ((["c.md", "b.md"], "in another order: `b.md`, `c.md`"), (["b.md"], "unknown `c.md`")):
            with self.assertRaises(Marks) as e:
                split_group(text, names)
            self.assertEqual(e.exception.args[0], said)


class GroupFooter(_Group):
    """The footer of a file group: one in the Doc naming the lead file, one in each file naming itself, and a file's
    is refreshed only when that file is written."""

    footer = True

    def test_each_file_has_its_own_footer_and_keeps_it_when_another_file_changes(self):
        self.init()
        tasks, notes = self.md.read_text(encoding="utf-8"), self.notes.read_text(encoding="utf-8")
        link = "https://docs.google.com/document/d/doc-1/edit"
        self.assertEqual([split_footer(text)[1][1:] for text in (tasks, notes)],
                         [[f"`{self.md.as_posix()}`", link], [f"`{self.notes.as_posix()}`", link]])
        self.assertEqual((split_footer(tasks)[0], split_footer(notes)[0]), (self.tasks, self.NOTES))
        doc = self.drive.docs["doc-1"]
        self.assertEqual(doc.count(FOOTER_MARK), 1)
        self.assertEqual(split_footer(doc)[1][1].strip("`"), self.md.as_posix())
        code, out, _ = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)
        self.drive.edit_in_ui("doc-1", "N-001 Write", "N-001 Rewrite")
        with patch("md2gdoc.footer_now", lambda md, link: [FOOTER_MARK + "later", f"`{md.as_posix()}`", link]):
            code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(self.md.read_text(encoding="utf-8"), tasks)
        self.assertEqual(split_footer(self.notes.read_text(encoding="utf-8"))[1],
                         [FOOTER_MARK + "later", f"`{self.notes.as_posix()}`", link])
        self.notes.write_text(split_footer(self.notes.read_text(encoding="utf-8"))[0], encoding="utf-8")
        code, _, _ = self.run_cmd("sync", str(self.md))  # a footer gone from one file comes back to that file
        self.assertEqual(code, EXIT_OK)
        self.assertIsNotNone(split_footer(self.notes.read_text(encoding="utf-8"))[1])
        self.assertEqual(self.md.read_text(encoding="utf-8"), tasks)


class Json(_WithDoc):
    """`--json`: one object on stdout, nothing on stderr, the same exit codes."""

    def run_json(self, *argv):
        code, out, err = self.run_cmd(*argv, "--json")
        self.assertEqual(err, "", argv)
        self.assertEqual(out.count("\n"), 1, out)
        obj = json.loads(out)
        self.assertEqual(obj["exit"], code)
        return code, obj

    def test_every_command_prints_one_object(self):
        code, obj = self.run_json("init", str(self.md))
        self.assertEqual((code, obj["reason"], obj["pushed"]), (EXIT_OK, "created", True))
        self.assertEqual(obj["link"], "https://docs.google.com/document/d/doc-1/edit")
        code, obj = self.run_json("status", str(self.md), "--dry-run")
        self.assertEqual((code, obj["reason"], obj["local_changed"], obj["dry_run"]), (EXIT_OK, "status", False, True))
        self.assertNotIn("doc_changed", obj)
        code, obj = self.run_json("push", str(self.md))
        self.assertEqual((code, obj["reason"], obj["pushed"]), (EXIT_OK, "nothing_to_push", False))
        code, obj = self.run_json("sync", str(self.md))
        self.assertEqual((code, obj["reason"]), (EXIT_OK, "in_sync"))
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("- [ ] T-001", "- [x] T-001")
                           + "- [ ] T-006 local\n", encoding="utf-8")  # the tick sends the push to the whole replace
        self.drive.edit_in_ui("doc-1", "- [ ] T-002", "- [x] T-002")
        code, obj = self.run_json("status", str(self.md))
        self.assertEqual((obj["local_changed"], obj["doc_changed"], obj["version"]), (True, True, 6))
        code, obj = self.run_json("pull", str(self.md))
        self.assertEqual((code, obj["reason"]), (EXIT_MOVED, "refused_file_changed"))
        self.assertIn("pull refused", obj["message"])
        self.drive.suggest_in_ui("doc-1", "## Notes", "## Notes\n\nSuggested paragraph.")
        code, obj = self.run_json("sync", str(self.md))
        self.assertEqual((code, obj["reason"], obj["suggestions"]), (EXIT_MOVED, "refused_suggestions", 1))
        self.assertNotIn("written", obj)
        self.drive.suggestions.clear()
        self.drive.edit_in_ui("doc-1", "\n\nSuggested paragraph.", "")
        code, obj = self.run_json("sync", str(self.md), "--dry-run")
        self.assertEqual((code, obj["reason"], obj["written"], obj["pushed"], obj["suggestions"]),
                         (EXIT_OK, "synced", False, False, 0))
        self.assertIn("+- [x] T-002", obj["diff_file"])
        self.assertIn("+- [ ] T-006 local", obj["diff_doc"])
        code, obj = self.run_json("sync", str(self.md))
        self.assertEqual((code, obj["reason"], obj["written"], obj["pushed"], obj["version"]),
                         (EXIT_OK, "synced", True, True, 9))  # the suggestion and its removal moved the version
        self.assertIn("+", obj["converter_diff"])  # the fake's blank line before T-006, reported, not an error

    def test_a_conflict_and_an_error_are_objects_too(self):
        self.run_json("init", str(self.md))
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("vendor", "vendor, ours"), encoding="utf-8")
        self.drive.edit_in_ui("doc-1", "vendor", "vendor, theirs")
        code, obj = self.run_json("sync", str(self.md))
        self.assertEqual((code, obj["reason"], obj["conflicts"], obj["written"], obj["pushed"]),
                         (EXIT_CONFLICT, "conflict", 1, True, False))
        self.assertIn("<<<<<<< api-edited", self.md.read_text(encoding="utf-8"))
        code, obj = self.run_json("push", str(self.md))
        self.assertEqual((code, obj["reason"]), (EXIT_CONFLICT, "markers"))
        other = Path(self.tmp.name) / "other.md"
        other.write_text("# x\n", encoding="utf-8")
        code, obj = self.run_json("status", str(other))
        self.assertEqual((code, obj["reason"], obj["command"], obj["file"], obj["dry_run"]),
                         (1, "error", "status", str(other), False))
        self.assertIn("no state file", obj["message"])
        obj = error_object("md2gdoc: Google error: x", ["sync", "./a.md", "--json", "--dry-run"])
        self.assertEqual(obj, {"command": "sync", "file": "a.md", "dry_run": True, "exit": 1, "reason": "error",
                               "message": "md2gdoc: Google error: x"})


class Merge(unittest.TestCase):
    base = "# T\n\n- [ ] a\n- [ ] b\n- [ ] c\n"

    def test_the_same_change_with_two_blank_lines_for_one_is_no_conflict(self):
        # PT-068: the file's form held two blank lines under a heading; both sides replaced the lines under it the
        # same way, the file with one blank line. Marked as a conflict, it came back at every sync.
        base = "### Done\n\n\nConfirmed\nRenamed:\n\n1. one\n2. two\n\n## Footer\n"
        ours = "### Done\n\n1. Confirmed\n2. Renamed:\n    1. one\n    2. two\n\n## Footer\n"
        theirs = "### Done\n\n\n1. Confirmed\n2. Renamed:\n    1. one\n    2. two\n\n## Footer\n"
        self.assertEqual(merge3(base, ours, theirs), (ours, 0))
        self.assertEqual(merge3(base, theirs, ours), (theirs, 0))  # the file's blank lines are the ones kept
        differs = theirs.replace("2. two", "2. two, edited")
        self.assertEqual(merge3(base, ours, differs)[1], 1)  # a word of difference is still a conflict
        # inside the chunk and at its end too
        self.assertEqual(merge3("# T\n\na\n\nz\n", "# T\n\nb\n\nc\n\nz\n", "# T\n\nb\n\n\nc\n\n\nz\n"),
                         ("# T\n\nb\n\nc\n\nz\n", 0))
        # a change of the blank lines alone, on one side, is that side's change as before
        self.assertEqual(merge3(base, base, base.replace("\n\n\n", "\n\n")), (base.replace("\n\n\n", "\n\n"), 0))

    def test_a_blank_line_against_none_is_still_a_conflict(self):
        # A blank line ends a paragraph, loosens a list, parts a heading from a rule: structure, not formatting.
        for ours, theirs in (("# T\n\nA\nB\n", "# T\n\nA\n\nB\n"), ("# T\n\n- a\n- b\n", "# T\n\n- a\n\n- b\n"),
                             ("# T\n\nTitle\n---\n", "# T\n\nTitle\n\n---\n")):
            with self.subTest(ours=ours):
                self.assertEqual(merge3("# T\n\nold\n", ours, theirs)[1], 1)
                self.assertEqual(merge3("# T\n\nold\n", theirs, ours)[1], 1)

    def test_a_blank_line_inside_a_fenced_block_is_code(self):
        base = "# T\n\n```\na\n```\n"
        ours, theirs = "# T\n\n```\nb\n\nc\n```\n", "# T\n\n```\nb\n\n\nc\n```\n"
        self.assertEqual(merge3(base, ours, theirs)[1], 1)
        indent = lambda t: t.replace("\n", "\n    ").replace("    \n", "\n")  # the fence under a list item
        self.assertEqual(merge3("- i\n\n    " + indent(base[5:]), "- i\n\n    " + indent(ours[5:]),
                                "- i\n\n    " + indent(theirs[5:]))[1], 1)
        # a fence line with an info string does not close the block it is in
        inner = "# T\n\n```md\n```py\nb\n\n{}c\n```\n"
        self.assertEqual(merge3("# T\n\n```md\n```py\na\n```\n", inner.format(""), inner.format("\n"))[1], 1)

    def test_one_sided_changes_and_ticks_are_taken(self):
        ours = self.base.replace("[ ] a", "[x] a")
        theirs = self.base.replace("[ ] c", "[x] c").replace("- [ ] b", "- [ ] b, edited")
        self.assertEqual(merge3(self.base, ours, theirs), ("# T\n\n- [x] a\n- [ ] b, edited\n- [x] c\n", 0))
        self.assertEqual(merge3(self.base, self.base, theirs), (theirs, 0))
        self.assertEqual(merge3(self.base, ours, ours), (ours, 0))

    def test_lines_added_at_the_same_place_on_both_sides_are_all_kept(self):
        self.assertEqual(merge3(self.base, self.base + "- [ ] d\n", self.base + "- [ ] e\n"),
                         (self.base + "- [ ] d\n- [ ] e\n", 0))
        self.assertEqual(merge3(self.base, self.base + "d\n", self.base + "d\ne\n"), (self.base + "d\ne\n", 0))
        self.assertEqual(merge3(self.base, self.base + "d\ne\n", self.base + "d\n"), (self.base + "d\ne\n", 0))
        self.assertEqual(merge3(self.base, self.base + "d\ne\n", self.base + "d\nf\n"),
                         (self.base + "d\ne\nf\n", 0))
        self.assertEqual(merge3(self.base, self.base + "d\ne\n", self.base + "f\ne\n"),
                         (self.base + "d\ne\nf\n", 0))
        self.assertEqual(merge3("", "Title\n=======\n", "Title\n=======\n"), ("Title\n=======\n", 0))

    def test_an_answer_takes_one_sides_lines_at_a_conflict_and_marks_nothing(self):
        base, ours, theirs = "# T\n\nline a\nb\nc\n", "# T\n\nline file\nb\nc, file\n", "# T\n\nline doc\nb, doc\nc\n"
        self.assertEqual(merge3(base, ours, theirs)[1], 1)
        self.assertEqual(merge3(base, ours, theirs, "api-edited"), ("# T\n\nline file\nb, doc\nc, file\n", 1))
        self.assertEqual(merge3(base, ours, theirs, "hand-edited"), ("# T\n\nline doc\nb, doc\nc, file\n", 1))
        # a chunk that is not merged line by line: the whole side
        self.assertEqual(merge3("a\nz\n", "a f\nmore\nz\n", "z\n", "api-edited"), ("a f\nmore\nz\n", 1))
        self.assertEqual(merge3("a\nz\n", "a f\nmore\nz\n", "z\n", "hand-edited"), ("z\n", 1))
        self.assertEqual(merge3(base, ours, base, "api-edited"), (ours, 0))

    def test_neighbouring_lines_changed_on_each_side_are_no_conflict(self):
        ours = self.base.replace("[ ] a", "[x] a").replace("[ ] c", "[x] c")
        theirs = self.base.replace("- [ ] b", "- [x] b").replace("[ ] c", "[x] c")
        self.assertEqual(merge3(self.base, ours, theirs), ("# T\n\n- [x] a\n- [x] b\n- [x] c\n", 0))
        merged, n = merge3(self.base, ours, self.base.replace("- [ ] a", "- [ ] a, theirs"))
        self.assertEqual(n, 1)
        self.assertIn("<<<<<<< api-edited\n- [x] a\n=======\n- [ ] a, theirs\n>>>>>>> hand-edited\n- [ ] b\n", merged)

    def test_lines_added_beside_a_changed_line_are_kept_around_it(self):
        ours = self.base.replace("- [ ] c", "- [x] c")
        self.assertEqual(merge3(self.base, ours, self.base + "- [ ] d\n"), (ours + "- [ ] d\n", 0))
        self.assertEqual(merge3(self.base, ours, self.base.replace("- [ ] c", "- [ ] b2\n- [ ] c")),
                         (ours.replace("- [x] c", "- [ ] b2\n- [x] c"), 0))
        gone = self.base.replace("- [ ] c\n", "")
        self.assertEqual(merge3(self.base, gone, self.base + "- [ ] d\n"), (gone + "- [ ] d\n", 0))

    def test_a_deletion_against_an_edit_is_a_conflict(self):
        merged, n = merge3(self.base, self.base.replace("- [ ] b\n", ""), self.base.replace("b", "b edited"))
        self.assertEqual(n, 1)
        self.assertIn("<<<<<<< api-edited\n=======\n- [ ] b edited\n>>>>>>> hand-edited\n", merged)

    def test_the_same_deletion_on_both_sides_is_not_a_conflict(self):
        gone = self.base.replace("- [ ] b\n", "")
        self.assertEqual(merge3(self.base, gone, gone), (gone, 0))


class PutBack(unittest.TestCase):
    """After a conflict (PT-070, PD-004): `put_back`, which gives a file the Doc's changes it was merged with where
    it holds what it held before them, and the property the design rests on, on random texts."""

    WAS = "# T\n\na\nb\nc\nd\n"
    KEPT = "# T\n\na\nb, doc\nnew, doc\nc\n"  # the Doc changed b, added a line under it and deleted d

    def test_a_file_as_it_was_gets_every_change_and_one_that_took_them_stays_as_it_is(self):
        self.assertEqual(put_back(self.WAS, self.KEPT, self.WAS), self.KEPT)
        self.assertEqual(put_back(self.WAS, self.KEPT, self.KEPT), self.KEPT)
        for answered in (self.KEPT.replace("a\n", "a, kept at a marker\n"), self.KEPT.replace("a\n", "one\ntwo\n"),
                         self.KEPT.replace("a\n", ""), self.KEPT + "added below\n"):
            with self.subTest(answered=answered):
                self.assertEqual(put_back(self.WAS, self.KEPT, answered), answered)

    def test_each_place_the_file_holds_as_it_was_gets_its_change_and_no_other(self):
        # restored but for its last line: the other places are as they were
        self.assertEqual(put_back(self.WAS, self.KEPT, "# T\n\na\nb\nc\nd, file\n"),
                         "# T\n\na\nb, doc\nnew, doc\nc\nd, file\n")
        # a change of the file's right beside one that adds or drops a line makes the place the file's
        self.assertEqual(put_back(self.WAS, self.KEPT, "# T\n\na, file\nb\nc\nd\n"), "# T\n\na, file\nb\nc\n")
        # the line the Doc changed, changed in the file since: the file's, and the places beside it by themselves
        self.assertEqual(put_back("a\nb\nc\n", "a\nb, doc\nc, doc\n", "a\nb, file\nc\n"), "a\nb, file\nc, doc\n")
        # a place whose line count the file changed is the file's as a whole
        self.assertEqual(put_back("a\nb\nc\n", "a\nb, doc\nc, doc\n", "a\nb, file\nmore\nc\n"),
                         "a\nb, file\nmore\nc\n")
        # a line the Doc added and the file lacks comes back; one the Doc deleted and the file holds goes again
        self.assertEqual(put_back("a\nm\nz\n", "a\nm\nnew\nz\n", "a, file\nm\nz\n"), "a, file\nm\nnew\nz\n")
        self.assertEqual(put_back("a\nb\nz\n", "a\nz\n", "a\nb\nz\nmore\n"), "a\nz\nmore\n")

    def test_nothing_is_put_back_where_a_line_would_be_written_twice(self):
        # the file moved the line the Doc's change wrote: the texts do not line up, and the file stands
        was, kept, target = "a\nb\nc\n", "a\nnew\nb\nc\n", "b\nnew\na\nc\n"
        self.assertEqual(put_back(was, kept, target), target)
        self.assertEqual(put_back("a\n\nb\n", "a\n\n\nb\n", "a\n\nb\n\nc\n"), "a\n\n\nb\n\nc\n")  # blank lines may

    def test_after_a_conflict_any_answer_syncs_at_once_and_writes_no_line_twice(self):
        # Random texts through the functions `cmd_sync` calls, both forms the same text: a base of unique lines,
        # each side editing, adding and deleting lines by itself. Where the merge marks a conflict, each marked
        # place is answered with the file's lines, the Doc's, both or a new line, or the file is restored; the Doc
        # is as it was, or changes again first. PLR-20261204-02: one conflict in twenty failed this.
        conflicts, again, restored = self.answered_at_random(70, 400)
        self.assertGreater(conflicts, 150)
        self.assertGreater(again, 30)
        self.assertGreater(restored, 20)

    def answered_at_random(self, seed, cases):
        """`cases` random pairs of edits, each conflict answered, synced and checked; how many conflicted, how many
        met a Doc changed again, how many were answered by a restored file."""
        rnd = random.Random(seed)
        count = [0]

        def edited(lines, side, rate=1.0):
            out = []
            for line in lines:
                r, count[0] = rnd.random() / rate, count[0] + 1
                out += ([f"{line} {side}{count[0]}"] if r < 0.2 else [] if r < 0.27
                        else [line, f"new{count[0]} {side}"] if r < 0.35 else [line])
            return out

        def answered(text):
            out, part, sides = [], None, ([], [])
            for line in text.split("\n"):
                if line == "<<<<<<< api-edited":
                    part, sides = 0, ([], [])
                elif line == "=======" and part == 0:
                    part = 1
                elif line == ">>>>>>> hand-edited" and part == 1:
                    part, count[0] = None, count[0] + 1
                    out += rnd.choice((sides[0], sides[1], sides[0] + sides[1], sides[1] + sides[0],
                                       [f"answer {count[0]}"]))
                elif part is None:
                    out.append(line)
                else:
                    sides[part].append(line)
            return "\n".join(out)

        def sync(state, file, doc):
            """`cmd_sync` on plain texts: the exit code, the state, the file and the Doc after it."""
            base, steps = state["local"], []
            if waits := pending(state):
                for was, kept in waits["steps"]:
                    file = put_back(was, kept, file)
                base, steps = waits["local"], waits["steps"]
            if file == base or doc == base:
                merged, conflicts = (doc if file == base else file), 0
            else:
                merged, conflicts = merge3(base, file, doc)
            if conflicts:
                return 2, {**state, "pending": {"local": doc, "snapshot": doc, "base": _base_id(state),
                                                "steps": _steps(steps, base, file, doc)}}, merged, doc
            return 0, {"local": merged, "snapshot": merged}, merged, merged

        def most(*texts):
            held = collections.Counter()
            for text in texts:
                held |= collections.Counter(text.split("\n"))
            return held

        conflicts = again = restored = 0
        for case in range(cases):
            base = [f"line{n}" for n in range(rnd.randrange(3, 9))]
            first = "\n".join(edited(base, "F"))
            file, doc = first, "\n".join(edited(base, "D"))
            state = {"local": "\n".join(base), "snapshot": "\n".join(base)}
            texts = [file, doc]  # every text a side or an answer held
            for attempt in range(8):
                code, state, merged, doc = sync(state, file, doc)
                if not code:
                    break
                conflicts += attempt == 0
                self.assertEqual(state["local"], "\n".join(base))  # the base stays until a sync completes
                was_restored = rnd.random() < 0.15
                file = rnd.choice((first, file)) if was_restored else answered(merged)
                restored += was_restored
                changed = rnd.random() < 0.25  # the Doc changes again before the answer is synced
                if changed:
                    doc, again = "\n".join(edited(doc.split("\n"), "E", 0.4)), again + 1
                texts += [file, doc]
                if not changed:
                    code, state, merged, doc = sync(state, file, doc)  # the Doc as it was: this sync ends it
                    self.assertEqual(code, 0, (case, texts))
                    if not was_restored:
                        self.assertEqual(merged, file, (case, texts))  # an answered file is sent as it is
                    break
            self.assertEqual(code, 0, case)
            self.assertNotIn("pending", state)
            self.assertEqual(sync(state, merged, doc), (0, state, merged, doc), case)  # in sync
            twice = collections.Counter(merged.split("\n")) - most(*texts)
            self.assertFalse(twice, (case, texts, merged))  # no line more often than a side or an answer held it
        return conflicts, again, restored


class Resolved(_WithDoc):
    """The same property through `sync` itself, on the fake Drive, for fewer texts (PT-070, PD-004)."""

    def test_random_conflicts_answered_at_random_sync_at_once_through_the_command(self):
        self.assertGreater(self.answered_at_random(704, 60), 20)

    def answered_at_random(self, seed, cases):
        """How many of `cases` random pairs of edits conflicted; each one answered, synced and checked."""
        rnd = random.Random(seed)
        count = [0]

        def edited(text, side):
            out = []
            for line in text.split("\n"):
                r, count[0] = rnd.random(), count[0] + 1
                if not line.startswith("- "):
                    out.append(line)
                else:
                    out += ([f"{line} {side}{count[0]}"] if r < 0.2 else [] if r < 0.27
                            else [line, f"- new{count[0]} {side}"] if r < 0.35 else [line])
            return "\n".join(out)

        def answer(m):
            ours, theirs = m.group(1), m.group(2)
            count[0] += 1
            return rnd.choice((ours, theirs, ours + theirs, f"- answer {count[0]}\n"))

        # the last marker ends the file with no newline where the Doc's side dropped the file's last lines
        block = re.compile(r"<<<<<<< api-edited\n(.*?)=======\n(.*?)>>>>>>> hand-edited(?:\n|$)", re.S)
        conflicts = 0
        for case in range(cases):
            self.tearDown()
            self.setUp()
            self.md.write_text("# T\n\n" + "".join(f"- line{n}\n" for n in range(rnd.randrange(3, 9))),
                               encoding="utf-8")
            self.run_cmd("init", str(self.md))
            self.md.write_text(edited(self.md.read_text(encoding="utf-8"), "F"), encoding="utf-8")
            self.drive.docs["doc-1"] = edited(self.drive.docs["doc-1"], "D")
            self.drive.versions["doc-1"] += 1
            held = [self.md.read_text(encoding="utf-8"), self.drive.docs["doc-1"]]
            code, _, _ = self.run_cmd("sync", str(self.md))
            if code == EXIT_CONFLICT:
                conflicts += 1
                restored = rnd.random() < 0.15
                text = held[0] if restored else block.sub(answer, self.md.read_text(encoding="utf-8"))
                self.md.write_text(text, encoding="utf-8")
                held.append(text)
                code, _, _ = self.run_cmd("sync", str(self.md))
                if not restored:
                    self.assertEqual(self.md.read_text(encoding="utf-8"), text, case)  # sent as it was answered
            text = self.md.read_text(encoding="utf-8")
            self.assertEqual((code, self.drive.docs["doc-1"]), (EXIT_OK, push_form(text)), (case, held))
            self.assertNotIn("pending", json.loads(state_path(self.md).read_text(encoding="utf-8")))
            most = collections.Counter()
            for one in held:
                most |= collections.Counter(one.split("\n"))
            self.assertFalse(collections.Counter(text.split("\n")) - most, (case, held, text))
            self.assertIn("in sync", self.run_cmd("sync", str(self.md))[1], case)
        return conflicts


class Forms(unittest.TestCase):
    """The two forms (PT-034): `replay` carries one side's hunks onto the other side's form, `doc_view` is the file
    without what the Doc cannot hold, and the footer is split off before either is compared."""

    file = "# T\n\n<!-- a note\n     for people -->\n\nAlso:\n- a\n- b\n\nEnd\n"
    doc = "# T\n\nAlso:\n\n- a\n- b\n\nEnd\n"  # the export: the comment gone, a blank line before the list

    def test_doc_view_drops_comment_blocks_and_the_blank_they_leave(self):
        self.assertEqual(doc_view(self.file), "# T\n\nAlso:\n- a\n- b\n\nEnd\n")
        self.assertEqual(doc_view("x <!-- inline --> y\n"), "x <!-- inline --> y\n")
        self.assertEqual(doc_view("<!-- never closed\nline\n"), "<!-- never closed\nline\n")  # prose, not a comment
        self.assertEqual(doc_view("```\n<!-- c -->\ncode\n```\n"), "```\n<!-- c -->\ncode\n```\n")
        self.assertEqual(doc_view("<!-- c -->\n\n# T\n"), "# T\n")

    def test_replay_carries_a_doc_change_onto_the_file_form(self):
        edited = self.doc.replace("- b", "- b, edited").replace("End", "End\n\nMore")
        self.assertEqual(replay(self.doc, edited, self.file),
                         self.file.replace("- b", "- b, edited").replace("End", "End\n\nMore"))

    def test_replay_carries_a_file_change_onto_the_doc_form(self):
        edited = self.file.replace("- a", "- a, edited").replace("for people", "for everyone")
        self.assertEqual(replay(doc_view(self.file), doc_view(edited), self.doc),
                         self.doc.replace("- a", "- a, edited"))

    def test_replay_of_a_first_line_only_the_base_writes_differently_replaces_it(self):
        """PT-054's gate: a state file whose snapshot holds an escape the normalizer now drops, on the first line;
        the hunk has no block before it and used to land at the target's end, a second copy of the line."""
        for first in ("# Q&A", "- R&D", "AT&T and more"):
            base, now = first.replace("&", "\\&") + "\n\nbody\n\nend", first + "\n\nbody\n\nend"
            self.assertEqual(replay(base, now, now), now)
        now = "AT&T\n\nmid\n\nQ&A"
        self.assertEqual(replay("AT\\&T\n\nmid\n\nQ\\&A", now, now), now)
        self.assertEqual(replay("a\\&b", "a&b", "a&b"), "a&b")

    def test_replay_on_the_same_form_is_the_new_text(self):
        new = self.doc.replace("Also:", "Also, now:").replace("- b\n", "")
        self.assertEqual(replay(self.doc, new, self.doc), new)

    def test_replay_at_a_converter_only_run_carries_the_run_and_loses_nothing(self):
        edited = self.doc.replace("Also:\n\n- a", "Also:\n\n- a0\n- a")  # the Doc adds a line after its blank
        self.assertEqual(replay(self.doc, edited, self.file), self.file.replace("Also:\n- a", "Also:\n\n- a0\n- a"))
        edited = self.doc.replace("Also:\n\n- a", "Also, a list:\n\n- a")
        self.assertEqual(replay(self.doc, edited, self.file), self.file.replace("Also:", "Also, a list:"))
        # a Doc paragraph inserted between a paragraph and a list keeps its blank lines in the file
        self.assertEqual(replay("Intro\n\nPara\n\n- x\n- y\n", "Intro\n\nPara\n\nNew\n\n- x\n- y\n",
                                "Intro\n\nPara\n- x\n- y\n"), "Intro\n\nPara\n\nNew\n\n- x\n- y\n")

    def test_replay_keeps_a_comment_a_hunk_spans_and_the_lines_of_a_reshaped_run(self):
        # the Doc deletes the paragraph after the comment: the comment stays, between blank lines
        self.assertEqual(replay(self.doc, self.doc.replace("Also:\n\n", ""), self.file),
                         "# T\n\n<!-- a note\n     for people -->\n\n- a\n- b\n\nEnd\n")
        # the Doc ticks a box the file holds as [-]: the comment and the [-] line's neighbours stay
        self.assertEqual(replay("# T\n\n- [ ] x\n- [ ] y\n", "# T\n\n- [x] x\n- [ ] y\n",
                                "# T\n\n<!-- c -->\n\n- [-] x\n- [ ] y\n"), "# T\n\n<!-- c -->\n\n- [x] x\n- [ ] y\n")
        # the Doc edits one of two continuation lines it indented: the other stays, the edited one in the Doc's form
        file, doc = "- item\nlazy one\nlazy two\n\nP\n", "- item\n  lazy one\n  lazy two\n\nP\n"
        self.assertEqual(replay(doc, doc.replace("lazy one", "lazy one, edited"), file),
                         "- item\n  lazy one, edited\nlazy two\n\nP\n")

    def test_split_footer_takes_the_label_and_its_three_items_and_no_three_bare_paragraphs(self):
        footer = [FOOTER_MARK + "2026-10-30 09:00am PDT", "`notes/a.md`", "https://docs.google.com/document/d/x/edit"]
        text = "# T\n\nbody\n\n" + "\n\n".join(footer) + "\n"
        self.assertEqual(split_footer(text), (text, None))  # bare, as before PT-047: body (PD-005, R8)
        self.assertEqual(split_footer(with_footer("# T\n\nbody\n", footer)), ("# T\n\nbody\n", footer))
        self.assertEqual(split_footer("# T\n\nbody\n"), ("# T\n\nbody\n", None))
        self.assertEqual(split_footer(FOOTER_MARK + "x\n\na\n"), (FOOTER_MARK + "x\n\na\n", None))
        self.assertEqual(split_footer("a\nb\nc\n"), ("a\nb\nc\n", None))


class Profiles(unittest.TestCase):
    """The config directory and the profile folder (PD-002), and which scope a run uses."""

    def setUp(self):
        self.env = {k: os.environ.pop(k, None)
                    for k in ("MD2GDOC_CONFIG_DIR", "MD2GDOC_ACCOUNT", "XDG_CONFIG_HOME", "APPDATA")}

    def tearDown(self):
        for k, v in self.env.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    def test_config_dir_is_the_override_then_xdg_then_the_home_default(self):
        self.assertEqual(config_dir(), Path.home() / ".config" / "md2gdoc")
        os.environ["XDG_CONFIG_HOME"] = "/xdg"
        self.assertEqual(config_dir(), Path("/xdg/md2gdoc"))
        os.environ["MD2GDOC_CONFIG_DIR"] = "/elsewhere"
        self.assertEqual(config_dir(), Path("/elsewhere"))

    def test_config_dir_on_windows_is_appdata(self):
        os.environ["APPDATA"] = r"C:\Users\me\AppData\Roaming"
        with patch.object(sys, "platform", "win32"):
            self.assertEqual(config_dir(), Path(r"C:\Users\me\AppData\Roaming") / "md2gdoc")
            os.environ["MD2GDOC_CONFIG_DIR"] = "/elsewhere"
            self.assertEqual(config_dir(), Path("/elsewhere"))
            del os.environ["MD2GDOC_CONFIG_DIR"], os.environ["APPDATA"]
            self.assertEqual(config_dir(), Path.home() / ".config" / "md2gdoc")
        self.assertEqual(config_dir(), Path.home() / ".config" / "md2gdoc")

    def test_profile_dir_is_the_flag_then_the_variable_then_default(self):
        os.environ["MD2GDOC_CONFIG_DIR"] = "/cfg"
        self.assertEqual(profile_dir(None), Path("/cfg/default"))
        os.environ["MD2GDOC_ACCOUNT"] = "work"
        self.assertEqual(profile_dir(None), Path("/cfg/work"))
        self.assertEqual(profile_dir("other"), Path("/cfg/other"))

    def test_token_scope_is_the_tokens_else_the_request_else_drive_file(self):
        self.assertEqual(token_scope(None, None), "drive.file")
        self.assertEqual(token_scope(None, "drive"), "drive")
        self.assertEqual(token_scope([SCOPE_URL + "drive"], None), "drive")
        self.assertEqual(token_scope([SCOPE_URL + "drive"], "drive"), "drive")
        with self.assertRaises(SystemExit) as e:
            token_scope([SCOPE_URL + "drive.file"], "drive")
        self.assertIn("logged in with --scope drive.file", str(e.exception))


if __name__ == "__main__":
    unittest.main()


class Inline(unittest.TestCase):
    """`inline`: a line's plain text and spans from the syntax the edit path writes; the rest is a whole replace."""

    def test_plain_and_escapes(self):
        self.assertEqual(inline(r"T-001 [PG-003] a \- dash, a_snake_case word"),
                         ("T-001 [PG-003] a - dash, a_snake_case word", []))

    def test_spans_in_characters(self):
        plain, spans = inline("Done with `inline code` and **bold**, *it* and ~~no~~ [vendor](https://e.com/v)")
        self.assertEqual(plain, "Done with inline code and bold, it and no vendor")
        self.assertEqual([(a, b, list(st)) for a, b, st in spans], [
            (10, 21, ["weightedFontFamily"]), (26, 30, ["bold"]), (32, 34, ["italic"]), (39, 41, ["strikethrough"]),
            (42, 48, ["link", "underline", "foregroundColor"])])
        self.assertEqual(spans[-1][2]["link"], {"url": "https://e.com/v"})

    def test_what_falls_back(self):
        for md in ("_italic_", "an <b>tag</b>", "![img](u)", "&amp;", "**open", "a `tick", '[t](u "title")',
                   "[`code`](u)"):
            with self.assertRaises(Fallback, msg=md):
                inline(md)


class Plan(unittest.TestCase):
    """`plan_edits` against the `documents.get` of fixture 04's Doc, kept in `04-task-list.doc.json`: the requests a
    diff becomes, and the diffs that must take the whole replace."""

    def setUp(self):
        self.doc = json.loads((FIXTURES / "04-task-list.doc.json").read_text(encoding="utf-8"))
        self.old = normalize((FIXTURES / "04-task-list.out.md").read_text(encoding="utf-8"))

    def plan(self, old, new):
        return plan_edits(self.doc, self.old.replace(old, new) if old else self.old, self.old.replace(*new)
                          if isinstance(new, tuple) else new)

    def kinds(self, reqs):
        return [next(iter(r)) for r in reqs]

    def test_a_word_change_edits_the_middle_and_restyles_the_paragraph(self):
        reqs = self.plan(None, ("Call the vendor", "Phone the vendor"))
        # the T-002 paragraph starts at 140; "Call" is at offset 6
        self.assertEqual(reqs[:2], [{"deleteContentRange": {"range": {"startIndex": 146, "endIndex": 150}}},
                                    {"insertText": {"location": {"index": 146}, "text": "Phone"}}])
        self.assertEqual(reqs[2]["updateTextStyle"]["range"], {"startIndex": 140, "endIndex": 140 + 39})
        self.assertEqual(len(reqs), 3)

    def test_a_style_change_suggestion_on_a_run_falls_back_like_an_insertion(self):
        doc = json.loads(json.dumps(self.doc))  # a suggestion that landed between push's count and this read (PT-029)
        run = next(el["paragraph"]["elements"][0]["textRun"] for el in doc["body"]["content"]
                   if "paragraph" in el and "Call the vendor" in el["paragraph"]["elements"][0]["textRun"]["content"])
        run["suggestedTextStyleChanges"] = {"suggest.1": {"textStyle": {"bold": True}}}
        with self.assertRaises(Fallback) as e:
            plan_edits(doc, self.old, self.old.replace("## Notes", "## Remarks"))
        self.assertEqual(e.exception.args, ("suggestion",))

    def test_a_styled_line_edit_sets_every_span_again(self):
        reqs = self.plan(None, ("T-003 Done item", "T-003 Finished item"))
        self.assertEqual(self.kinds(reqs), ["deleteContentRange", "insertText", "updateTextStyle", "updateTextStyle",
                                            "updateTextStyle"])
        self.assertEqual(reqs[3]["updateTextStyle"]["textStyle"]["weightedFontFamily"]["fontFamily"], "Roboto Mono")
        self.assertEqual(reqs[4]["updateTextStyle"]["textStyle"], {"bold": True})

    def test_a_heading_edit_keeps_the_style_and_a_level_change_sets_it(self):
        reqs = self.plan(None, ("## Notes", "## Remarks"))
        self.assertEqual(self.kinds(reqs), ["deleteContentRange", "insertText", "updateTextStyle"])
        reqs = self.plan(None, ("## Notes", "### Notes"))
        self.assertEqual(reqs[0]["updateParagraphStyle"]["paragraphStyle"], {"namedStyleType": "HEADING_3"})
        # the named style goes before the spans, which it would clear (PT-052, probe 4)
        self.assertEqual(self.kinds(reqs), ["updateParagraphStyle", "updateTextStyle"])

    def test_new_lines_go_in_after_the_paragraph_before_them(self):
        reqs = self.plan(None, ("and **bold**\n", "and **bold**\n- [ ] T-004 new box\n"))
        self.assertEqual(reqs[0], {"insertText": {"location": {"index": 249}, "text": "\nT-004 new box"}})
        self.assertEqual(reqs[1]["updateTextStyle"]["range"], {"startIndex": 250, "endIndex": 263})
        self.assertEqual(self.kinds(reqs), ["insertText", "updateTextStyle"])  # the box is inherited

    def test_a_paragraph_after_a_list_drops_the_bullet_and_after_a_heading_the_style(self):
        reqs = self.plan(None, ("and **bold**\n", "and **bold**\n\nA closing line.\n"))
        self.assertEqual(self.kinds(reqs), ["insertText", "deleteParagraphBullets", "updateTextStyle", "insertText",
                                            "deleteParagraphBullets"])  # the line, then its blank, both inherit
        # the blank after a heading is no paragraph; the one before the list is, and both inherit the heading style
        reqs = self.plan(None, ("## Open\n", "## Open\n\nAn intro.\n"))
        self.assertEqual(self.kinds(reqs), ["insertText", "updateParagraphStyle", "insertText",
                                            "updateParagraphStyle", "updateTextStyle"])  # the style, then the spans
        self.assertEqual(reqs[0], {"insertText": {"location": {"index": 42}, "text": "\n"}})
        self.assertEqual(reqs[-2]["updateParagraphStyle"]["paragraphStyle"], {"namedStyleType": "NORMAL_TEXT"})

    def test_lines_after_a_nested_item_drop_its_bullet_and_indent_and_a_new_item_there_falls_back(self):
        reqs = self.plan(None, ("4-space indent\n", "4-space indent\n\nSome prose here.\n\n"))
        drop = ["deleteParagraphBullets", "updateParagraphStyle"]  # the indent a nested bullet leaves (PT-052, probe 3)
        self.assertEqual(self.kinds(reqs), ["insertText", *drop, "insertText", *drop, "updateTextStyle",
                                            "insertText", *drop])
        self.assertEqual(reqs[2]["updateParagraphStyle"]["fields"], "indentStart,indentFirstLine")
        with self.assertRaises(Fallback) as e:
            self.plan(None, ("4-space indent\n", "4-space indent\n- [ ] a box after the child\n"))
        self.assertEqual(e.exception.args, ("nesting",))

    def test_the_cells_of_the_features_table_hold(self):
        """One case per cell of features.md "Which push writes what" that no other test pins."""
        in_place = (
            ("## Open\n\n", "## Open\n\n- [ ] a box after the heading\n"),
            ("## Notes\n", "## Notes\n\n### A new heading\n"),
            ("\n## Notes\n\n", "\n"),
            ("    - [ ] sub-task with 4-space indent\n", ""),
            ("- [ ] T-002 Call the vendor (due 2026-10-24)\n", ""),
        )
        for old, new in in_place:
            self.assertTrue(self.plan(None, (old, new)), (old, new))
        for why, old, new in (
            ("layout", "and **bold**\n", "and **bold**\n- a bullet after the checklist\n"),
            ("list", "    - [ ] sub-task", "- [ ] sub-task"),
            ("list", "Last synced: 2026-10-21", "- Last synced: 2026-10-21"),
        ):
            with self.assertRaises(Fallback, msg=(old, new)) as e:
                self.plan(None, (old, new))
            self.assertEqual(e.exception.args, (why,), (old, new))
        doc = json.loads((FIXTURES / "13-list-kinds.doc.json").read_text(encoding="utf-8"))
        old = normalize((FIXTURES / "13-list-kinds.out.md").read_text(encoding="utf-8"))
        self.assertTrue(plan_edits(doc, old, old.replace("- Dash two\n", "- Dash two\n- Dash three\n")))
        for why, a, b in (("list", "- Dash one\n", "- Dash zero\n- Dash one\n"),
                          ("layout", "- Dash two\n", "- Dash two\n- [ ] a box after the bullets\n"),
                          ("layout", "- Dash two", "1. Dash two"),
                          ("list", "+ Plus one\n+ Plus two", "- Plus one\n- Plus two")):
            with self.assertRaises(Fallback, msg=(a, b)) as e:
                plan_edits(doc, old, old.replace(a, b))
            self.assertEqual(e.exception.args, (why,), (a, b))

    def test_a_first_line_goes_in_before_the_first_paragraph(self):
        reqs = self.plan(None, "Top line\n\n" + self.old)
        self.assertEqual(reqs[0], {"insertText": {"location": {"index": 1}, "text": "Top line\n"}})
        named = next(r["updateParagraphStyle"] for r in reqs if "updateParagraphStyle" in r)
        self.assertEqual(named["range"], {"startIndex": 1, "endIndex": 10})

    def test_a_fresh_checkbox_or_star_bullet_is_created_and_a_fresh_dash_bullet_falls_back(self):
        reqs = self.plan(None, ("word.\n", "word.\n\n- [ ] a box under the notes\n"))
        # the box goes in first, then the blank line before it, an empty paragraph
        self.assertEqual(self.kinds(reqs), ["insertText", "updateTextStyle", "createParagraphBullets", "insertText"])
        self.assertEqual(reqs[2]["createParagraphBullets"]["bulletPreset"], "BULLET_CHECKBOX")
        self.assertEqual(reqs[3], {"insertText": {"location": {"index": 329}, "text": "\n"}})
        with self.assertRaises(Fallback) as e:
            self.plan(None, ("word.\n", "word.\n\n- a bullet under the notes\n"))
        self.assertEqual(e.exception.args, ("list",))
        reqs = self.plan(None, ("word.\n", "word.\n\n* a star bullet under the notes\n"))  # a footer item's shape
        self.assertEqual(reqs[2]["createParagraphBullets"]["bulletPreset"], "BULLET_DISC_CIRCLE_SQUARE")
        reqs = self.plan(None, ("and **bold**\n", "and **bold**\n\nA label\n\n* a star bullet after the checklist\n"))
        self.assertEqual([r["createParagraphBullets"]["bulletPreset"] for r in reqs if "createParagraphBullets" in r],
                         ["BULLET_DISC_CIRCLE_SQUARE"])
        at = self.kinds(reqs).index("createParagraphBullets")
        self.assertEqual(self.kinds(reqs)[at - 2:at], ["deleteParagraphBullets", "updateTextStyle"])  # the box first
        with self.assertRaises(Fallback):  # after an item of another list, no paragraph between
            self.plan(None, ("and **bold**\n", "and **bold**\n\n* a star bullet after the checklist\n"))

    def test_deleted_paragraphs_go_in_one_range_and_the_last_through_the_newline_before_it(self):
        gone = "- [ ] T-002 Call the vendor (due 2026-10-24)\n    - [ ] sub-task with 4-space indent\n"
        reqs = self.plan(None, (gone, ""))
        self.assertEqual(reqs, [{"deleteContentRange": {"range": {"startIndex": 140, "endIndex": 208}}}])
        reqs = self.plan(None, ("\nPlain paragraph with a - dash, an & ampersand, 50% and a_snake_case word.\n", "\n"))
        self.assertEqual(reqs, [{"deleteContentRange": {"range": {"startIndex": 255, "endIndex": 329}}}])

    def test_what_falls_back_and_why(self):
        for why, old, new in (
            ("tick", "- [ ] T-002", "- [x] T-002"),
            ("tick", "and **bold**\n", "and **bold**\n- [x] T-004 born ticked\n"),
            ("nesting", "and **bold**\n", "and **bold**\n    - [ ] a new child\n"),
            ("list", "- [ ] T-002", "* [ ] T-002"),
            ("layout", "- [ ] T-002", "1. T-002"),
            ("list", "Plain paragraph", "- [ ] Plain paragraph"),
            ("blank", "## Notes", "- [ ] Notes"),
            ("structure", "## Notes\n", "## Notes\n\n| a | b |\n| --- | --- |\n"),
            ("structure", "## Notes\n", "## Notes\n\n```\ncode\n```\n"),
            ("structure", "## Notes\n", "## Notes\n\n---\n"),
            ("layout", "word.\n", "word.\nA second line of the same paragraph.\n"),
            ("blank", "T-002 Call the vendor (due 2026-10-24)\n", "T-002 Call the vendor (due 2026-10-24)\n\n"),
            ("inline", "Plain paragraph", "Plain _paragraph_"),
        ):
            with self.assertRaises(Fallback, msg=(old, new)) as e:
                self.plan(None, (old, new))
            self.assertEqual(e.exception.args, (why,), (old, new))

    def test_a_nested_item_is_edited_in_place_and_a_new_one_after_it_takes_its_level(self):
        reqs = self.plan(None, ("sub-task with", "subtask with"))  # PT-052, probe 1, F
        self.assertEqual(self.kinds(reqs), ["deleteContentRange", "updateTextStyle"])
        child = "    - [ ] sub-task with 4-space indent\n"
        reqs = self.plan(None, (child, child + "    - [ ] a second child\n"))  # probe 1, G: the level is inherited
        self.assertEqual(self.kinds(reqs), ["insertText", "updateTextStyle"])
        self.assertEqual(reqs[0]["insertText"]["text"], "\na second child")
        for new in (child + "- [ ] a box at the margin after the child\n",  # it would take the child's level
                    child + "        - [ ] a grandchild\n"):
            with self.assertRaises(Fallback, msg=new) as e:
                self.plan(None, (child, new))
            self.assertEqual(e.exception.args, ("nesting",), new)
        with self.assertRaises(Fallback) as e:  # the child made prose: its bullet removed would leave the indent
            self.plan(None, ("    - [ ] sub-task with 4-space indent", "sub-task with 4-space indent"))
        self.assertEqual(e.exception.args, ("layout",))

    def test_a_numbered_or_nested_list_where_none_is_goes_in_as_one_fresh_list(self):
        new = "word.\n\n1. one\n    1. sub **bold**\n        1. deep\n2. two\n"  # PT-052, probe 2, A
        reqs = self.plan(None, ("word.\n", new))
        self.assertEqual(self.kinds(reqs), ["insertText", "updateParagraphStyle", "updateTextStyle", "updateTextStyle",
                                            "updateTextStyle", "updateTextStyle", "updateTextStyle",
                                            "createParagraphBullets", "insertText"])  # the named style, then spans
        self.assertEqual(reqs[0], {"insertText": {"location": {"index": 329},
                                                  "text": "\none\n\tsub bold\n\t\tdeep\ntwo"}})
        bold = next(r["updateTextStyle"] for r in reqs
                    if r.get("updateTextStyle", {}).get("textStyle") == {"bold": True})
        self.assertEqual(bold["range"], {"startIndex": 339, "endIndex": 343})  # past the line's tab
        bullets = reqs[-2]["createParagraphBullets"]
        self.assertEqual((bullets["range"], bullets["bulletPreset"]),
                         ({"startIndex": 330, "endIndex": 355}, "NUMBERED_DECIMAL_ALPHA_ROMAN"))
        for marker, preset in (("1)", "NUMBERED_DECIMAL_ALPHA_ROMAN_PARENS"), ("*", "BULLET_DISC_CIRCLE_SQUARE"),
                               ("- [ ]", "BULLET_CHECKBOX")):
            reqs = self.plan(None, ("word.\n", f"word.\n\n{marker} one\n    {marker} sub\n"))
            self.assertEqual(reqs[-2]["createParagraphBullets"]["bulletPreset"], preset, marker)
        for why, lines in (("list", "- one\n    - sub\n"), ("list", "3. three\n4. four\n"),
                           ("list", "1. one\n    * sub\n"), ("list", "1. one\n        1. skipped a level\n"),
                           ("tick", "- [ ] one\n    - [x] sub\n")):
            with self.assertRaises(Fallback, msg=lines) as e:
                self.plan(None, ("word.\n", "word.\n\n" + lines))
            self.assertEqual(e.exception.args, (why,), lines)

    def test_a_list_the_edits_cannot_change_is_written_again_whole(self):
        doc = json.loads((FIXTURES / "13-list-kinds.doc.json").read_text(encoding="utf-8"))
        old = normalize((FIXTURES / "13-list-kinds.out.md").read_text(encoding="utf-8"))
        paras = _paragraphs(doc)
        first = next(p for p in paras if p.plain == "Paren one")
        last = next(p for p in paras if p.plain == "Paren two")
        # a child under an item that has none: no request nests an item of a list that exists (PT-009, probe 9)
        reqs = plan_edits(doc, old, old.replace("2) Paren two\n", "2) Paren two changed\n    1) a child\n"))
        self.assertEqual(reqs[0], {"deleteContentRange": {"range": {"startIndex": first.start, "endIndex": last.end}}})
        self.assertEqual(reqs[1], {"insertText": {"location": {"index": first.start},
                                                  "text": "Paren one\nParen two changed\n\ta child\n"}})
        self.assertEqual(self.kinds(reqs)[2], "updateParagraphStyle")
        self.assertEqual(reqs[-1]["createParagraphBullets"]["bulletPreset"], "NUMBERED_DECIMAL_ALPHA_ROMAN_PARENS")
        # with a second change elsewhere: the heading's edit is planned as before, after the list's (index order)
        for new in (old.replace("* Star one", "* Star 1").replace("* Star two\n", "* Star two\n    * a child\n"),
                    old.replace("* Star one\n", "").replace("* Star two\n", "* Star two\n    * a child\n"),
                    old.replace("* Star one\n", "* Star one\n    * kid\n").replace("* Star two\n",
                                                                                 "* Star two\n    * a child\n")):
            reqs = plan_edits(doc, old, new)  # every stretch inside the list is in its one rewrite (the gate, PT-052)
            self.assertEqual((self.kinds(reqs)[0], self.kinds(reqs)[-1], self.kinds(reqs).count("insertText")),
                             ("deleteContentRange", "createParagraphBullets", 1), new)
        both = old.replace("2) Paren two\n", "2) Paren two\n    1) a child\n").replace("## Boxes", "## Checkboxes")
        reqs = plan_edits(doc, old, both)
        self.assertEqual(self.kinds(reqs).count("createParagraphBullets"), 1)
        gone = {"deleteContentRange": {"range": {"startIndex": first.start, "endIndex": last.end}}}
        self.assertGreater(reqs.index(gone), 0)  # the heading is further down, so its requests come first
        self.assertGreater(reqs[0]["deleteContentRange"]["range"]["startIndex"], last.end)
        # a paragraph made a numbered list, and stars turned into numbers
        self.assertTrue(plan_edits(doc, old, old.replace("Stars:\n\n* Star one\n* Star two",
                                                           "Stars:\n\n1. Star one\n2. Star two")))
        for why, a, b in (("nesting", "- Dash two\n", "- Dash two\n    - a child\n"),  # no preset makes a dash
                          ("nesting", "3. Three\n4. Four\n", "3. Three\n    1. a child\n4. Four\n"),  # from 3
                          ("nesting", "- [ ] open box\n", "- [ ] open box\n    - [ ] a child\n")):  # a ticked box
            with self.assertRaises(Fallback, msg=(a, b)) as e:
                plan_edits(doc, old, old.replace(a, b))
            self.assertEqual(e.exception.args, (why,), (a, b))

    def test_a_new_resolved_line_beside_boxes_is_inserted_as_an_open_box(self):
        line = "- [ ] T-002 Call the vendor (due 2026-10-24)\n"
        reqs = self.plan(None, (line, line + "- [-] T-002b resolved before it was ever in the Doc\n"))  # PT-036
        self.assertEqual(self.kinds(reqs)[0], "insertText")
        self.assertIn("T-002b resolved", reqs[0]["insertText"]["text"])

    def test_a_doc_that_does_not_match_its_export_falls_back(self):
        with self.assertRaises(Fallback) as e:
            plan_edits(self.doc, self.old.replace("Call the vendor", "Ring the vendor"), self.old)
        self.assertEqual(e.exception.args, ("mapping",))
        doc = json.loads((FIXTURES / "13-list-kinds.doc.json").read_text(encoding="utf-8"))
        with self.assertRaises(Fallback) as e:
            plan_edits(doc, self.old, self.old)
        self.assertEqual(e.exception.args, ("mapping",))

    def test_the_list_kinds_of_fixture_13_map_and_a_text_edit_in_each_is_planned(self):
        doc = json.loads((FIXTURES / "13-list-kinds.doc.json").read_text(encoding="utf-8"))
        old = normalize((FIXTURES / "13-list-kinds.out.md").read_text(encoding="utf-8"))
        for word in ("Star two", "Plus two", "Dash two", "Four", "Paren two", "open box", "struck"):
            reqs = plan_edits(doc, old, old.replace(word, word.upper()))
            self.assertEqual(self.kinds(reqs)[:2], ["deleteContentRange", "insertText"], word)
        reqs = plan_edits(doc, old, old.replace("- [ ] open box\n", "- [ ] open box\n- [ ] second box\n"))
        self.assertEqual(self.kinds(reqs), ["insertText", "updateTextStyle"])
        # an item put into a numbered list renumbers the rest in the file; the Doc numbers them itself
        reqs = plan_edits(doc, old, old.replace("3. Three\n4. Four\n", "3. Three\n4. Three and a half\n5. Four\n"))
        # the diff pairs "4. Four" with the new line and adds "5. Four" after it: the extra first, then the edit
        self.assertEqual(self.kinds(reqs), ["insertText", "updateTextStyle", "deleteContentRange", "insertText",
                                            "updateTextStyle"])
        with self.assertRaises(Fallback) as e:
            plan_edits(doc, old, old.replace("4. Four", "4) Four"))
        self.assertEqual(e.exception.args, ("list",))


class Blocks(unittest.TestCase):
    """`plan_edits` against the `documents.get` of fixture 19's Doc, which holds two tables, a code block, a quote,
    a rule and an image (PT-055): edits beside a sealed block, and what stays a whole replace."""

    def setUp(self):
        self.doc = json.loads((FIXTURES / "19-sealed-blocks.doc.json").read_text(encoding="utf-8"))
        self.old = normalize((FIXTURES / "19-sealed-blocks.out.md").read_text(encoding="utf-8"),
                             (FIXTURES / "19-sealed-blocks.src.md").read_text(encoding="utf-8"))
        self.blocks = [(p.start, p.end) for p in _paragraphs(self.doc) if p.kind == "block"]

    def plan(self, old, new):
        self.assertIn(old, self.old)
        return plan_edits(self.doc, self.old, self.old.replace(old, new))

    def ranges(self, reqs):
        """What each stretch deletes and where it inserts; the style requests after them count the new text."""
        for req in reqs:
            kind, body = next(iter(req.items()))
            if kind == "deleteContentRange":
                yield body["range"]["startIndex"], body["range"]["endIndex"]
            elif kind == "insertText":  # one past, so that an insertion at a block's start index counts as in it
                yield body["location"]["index"], body["location"]["index"] + 1

    def test_the_doc_maps_with_six_sealed_blocks(self):
        self.assertEqual(len(self.blocks), 6)  # two tables, the code, the quote, the rule, the image
        self.assertEqual(sum("table" in el for el in self.doc["body"]["content"]), 2)
        self.assertEqual(plan_edits(self.doc, self.old, self.old), [])

    def test_edits_beside_a_block_stay_outside_it(self):
        for old, new in (("Para before the table.", "Para before the table, edited."),
                         ("Para after the table.", "Para after it."),
                         ("- item two\n", "- item two\n- item three\n"),
                         ("Para before the table.\n", "Para before the table.\n\nA new paragraph.\n"),
                         ("## Beta", "### Beta renamed"),
                         ("box after a table", "box after the table"),
                         ("2. two", "    1. two"),  # the list rewrite, a blank paragraph between it and the table
                         ("Last.", "Last one.\n\nThe very last."),
                         ("- item one\n- item two\n", "- item one\n"),  # an item removed, a blank line then the code
                         # at a block's edge the diff may place the change either way; it is placed off the block
                         ("| 1 | 2 |\n\n", "| 1 | 2 |\n\nRight after the table.\n\n"),
                         ("item two\n\n", "item two\n\nRight before the code.\n\n"),
                         ("\nPara after the table.\n", "")):
            reqs = self.plan(old, new)
            self.assertTrue(reqs, old)
            for start, end in self.ranges(reqs):
                for a, b in self.blocks:  # no request reaches into a block or deletes across one
                    self.assertTrue(end <= a or start >= b, (old, start, end, a, b))

    def test_a_block_changed_added_or_removed_and_a_paragraph_removed_at_its_edge_fall_back(self):
        for why, old, new in (("structure", "| 1 | 2 |", "| 1 | 3 |"),
                              ("structure", "x = 1", "x = 2"),
                              ("structure", "> a quote line", "> another quote line"),
                              ("structure", "Last.", "Last.\n\n| z |\n| --- |\n| 9 |"),
                              ("structure", "iVBOR", "iVBOX"),               # the image's data, in its definition
                              ("structure", "\n---\n", "\n"),                # the rule removed
                              ("structure", "Para after the quote.\n\n", ""),   # all there is between two blocks
                              ("structure", "Para before the table.\n\n", ""),  # a heading left against the table
                              ("blank", "| c |\n| --- |\n| 3 |\n\n", "")):   # a table removed from between two lists
            with self.assertRaises(Fallback, msg=old) as e:
                self.plan(old, new)
            self.assertEqual(e.exception.args, (why,), old)

    def test_a_line_glued_under_a_block_and_a_last_line_that_reads_as_a_definition(self):
        with self.assertRaises(Fallback) as e:  # with no blank between, a reader takes the line into the quote
            self.plan("> its second line\n\nPara after the quote.", "> its second line\nPara after the quote.")
        self.assertEqual(e.exception.args, ("layout",))
        # only the export's own image definition is set aside; a person's `[word]: text` is a line like any other
        reqs = self.plan("Last.", "Last.\n\n[word]: text")
        self.assertEqual([r["insertText"]["text"] for r in reqs if "insertText" in r], ["\n[word]: text", "\n"])

    def test_a_doc_that_ends_with_a_table_maps_past_the_empty_paragraph_after_it(self):
        doc = json.loads(json.dumps(self.doc))
        content = doc["body"]["content"]
        table = json.loads(json.dumps(next(el for el in content if "table" in el)))
        size, at = table["endIndex"] - table["startIndex"], content[-1]["endIndex"]
        table["startIndex"], table["endIndex"] = at + 1, at + 1 + size
        for start in (at, at + 1 + size):  # an empty paragraph before the table, as after any paragraph, and after
            content.append({"startIndex": start, "endIndex": start + 1, "paragraph": {
                "elements": [{"textRun": {"content": "\n"}}], "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"}}})
        content.insert(-1, table)
        old, defs = self.old.split("\n[image1]: ")
        old = old + "\n| a | b |\n| --- | --- |\n| 1 | 2 |\n\n[image1]: " + defs
        reqs = plan_edits(doc, old, old.replace("Para after the table.", "Para after it."))
        self.assertEqual([next(iter(r)) for r in reqs], ["deleteContentRange", "insertText", "updateTextStyle"])
        with self.assertRaises(Fallback):  # nothing is added after the table that ends the Doc
            plan_edits(doc, old, old.replace("| 1 | 2 |\n\n[image1]", "| 1 | 2 |\n\nThe end.\n\n[image1]"))

    def test_a_block_only_the_doc_shows_is_structure_as_before(self):
        doc = json.loads(json.dumps(self.doc))  # a line break typed inside a paragraph: plain lines to the export
        runs = (el["paragraph"]["elements"][0].get("textRun", {}) for el in doc["body"]["content"] if "paragraph" in el)
        run = next(r for r in runs if r.get("content") == "Last.\n")
        run["content"] = "La\u000bst.\n"
        with self.assertRaises(Fallback) as e:
            plan_edits(doc, self.old, self.old.replace("Para after the table.", "Para after it."))
        self.assertEqual(e.exception.args, ("structure",))


class Suggestions(unittest.TestCase):
    """`pending_suggestions` over the shapes a `documents.get` uses for a suggestion."""

    def test_every_suggested_key_names_the_suggestion_wherever_it_sits(self):
        doc = {"suggestionsViewMode": "SUGGESTIONS_INLINE", "revisionId": "r", "documentStyle": {},
               "body": {"content": [
                   {"paragraph": {"elements": [{"textRun": {"content": "a\n", "textStyle": {},
                                                             "suggestedInsertionIds": ["s1"]}}]}},
                   {"paragraph": {"elements": [{"textRun": {"content": "b\n", "suggestedDeletionIds": ["s2"]}},
                                               {"textRun": {"content": "c\n", "suggestedTextStyleChanges": {
                                                   "s3": {"textStyle": {"bold": True}}}}}],
                                  "paragraphStyle": {"suggestedParagraphStyleChanges": {}},
                                  "suggestedBulletChanges": {"s1": {}}}},
                   {"table": {"tableRows": [{"tableCells": [{"content": [{"paragraph": {"elements": [
                       {"textRun": {"content": "d\n", "suggestedInsertionIds": ["s4"]}}]}}]}]}]}},
                   {"paragraph": {"elements": [{"inlineObjectElement": {"inlineObjectId": "kix.1",
                                                                         "suggestedInsertionIds": ["s5"]}}]}}]},
               "inlineObjects": {"kix.1": {"suggestedInsertionId": "s5"}},  # one id, not a list: never its letters
               "lists": {"kix.2": {"suggestedInsertionId": "s6", "suggestedDeletionIds": ["s7"]}}}
        self.assertEqual(pending_suggestions(doc), {"s1", "s2", "s3", "s4", "s5", "s6", "s7"})
        self.assertEqual(pending_suggestions(json.loads((FIXTURES / "04-task-list.doc.json").read_text("utf-8"))),
                         set())


class Carry(unittest.TestCase):
    """The comments read before a whole replace and written again after it."""

    RESP = {"tabs": [{"documentTab": {
        "body": {"content": [{"startIndex": 0, "endIndex": 1, "sectionBreak": {}},
                             {"startIndex": 1, "endIndex": 12, "paragraph": {"elements": [
                                 {"textRun": {"content": "First line\n"}}]}},
                             {"startIndex": 12, "endIndex": 29, "paragraph": {"elements": [
                                 {"textRun": {"content": "An ALPHA second\n"}}]}}]},
        "commentAnchors": {"a1": {"ranges": [{"startIndex": 15, "endIndex": 20}]}}}}],
        "comments": [
            {"commentId": "c1", "status": "OPEN", "anchorId": "a1", "headPost": {"author": {"displayName": "Ann"},
             "content": "why alpha?"}, "replies": [{"author": {"displayName": "Bob"}, "content": "because"}]},
            {"commentId": "c2", "status": "OPEN", "anchorId": "gone", "headPost": {"author": {}, "content": "orphan"}},
            {"commentId": "c3", "status": "RESOLVED", "anchorId": "a1", "headPost": {"author": {}, "content": "done"}}]}

    def test_anchored_comments_read_the_text_its_paragraph_and_the_replies(self):
        cs = anchored_comments(self.RESP)
        self.assertEqual([(c["id"], c["anchored"], c["para"], c["offset"]) for c in cs],
                         [("c1", "ALPHA", "An ALPHA second", 3), ("c2", None, None, None)])
        self.assertEqual((cs[0]["author"], cs[0]["replies"]), ("Ann", [("Bob", "because")]))

    def test_carry_over_writes_each_comment_again_and_deletes_the_orphan(self):
        drive = FakeDrive()
        drive.create("t", "First line\n\nAn ALPHA second\n", None)
        drive.comment_in_ui("doc-1", "ALPHA", "why alpha?", author="Ann", replies=[("Bob", "because")])
        drive.comment_in_ui("doc-1", "First", "a first comment", author="token user")
        before = anchored_comments(drive.get_doc("doc-1", comments=True))
        drive.update("doc-1", "First line\n\nAn ALPHA second, edited\n")
        self.assertEqual([c["anchored"] for c in drive.comments["doc-1"]], [None, None])
        result = carry_comments(drive, "doc-1", before)
        self.assertEqual(result, {"carried": 2, "unplaced": [], "undeleted": 1})
        kept = [(c["anchored"], c["content"], c["author"]) for c in drive.comments["doc-1"]]
        self.assertEqual(kept, [(None, "why alpha?", "Ann"),
                                ("ALPHA", "why alpha?\n\n(carried over a sync; by Ann)", "token user"),
                                ("First", "a first comment\n\n(carried over a sync; by token user)", "token user")])
        self.assertEqual(drive.comments["doc-1"][1]["replies"],
                         [("token user", "because\n\n(carried over a sync; by Bob)")])

    def test_a_repeated_word_goes_back_to_its_own_occurrence_and_an_image_keeps_the_count(self):
        drive = FakeDrive()
        drive.create("t", "echo echo\n\nAn echo here\n", None)
        drive.comment_in_ui("doc-1", "echo", "the third one")
        before = anchored_comments(drive.get_doc("doc-1", comments=True))
        before[0].update(para="An echo here", offset=3)  # the fake anchors the first echo; a reader chose the third
        drive.update("doc-1", "echo echo\n\nAn echo here\n")
        drive.insert_comment = lambda doc_id, s, e, content: drive.calls.append(f"insert {s}-{e}") or "c9"
        drive.delete_comment = lambda doc_id, cid: None
        carry_comments(drive, "doc-1", before)
        self.assertIn("insert 15-19", drive.calls)  # 1 + len("echo echo\n") + len("\n") + 3
        resp = {"tabs": [{"documentTab": {"body": {"content": [
            {"startIndex": 1, "endIndex": 5, "paragraph": {"elements": [
                {"startIndex": 1, "endIndex": 2, "inlineObjectElement": {}}, {"textRun": {"content": "ab\n"}}]}},
            {"startIndex": 5, "endIndex": 10, "paragraph": {"elements": [{"textRun": {"content": "WORD\n"}}]}}]},
            "commentAnchors": {"a": {"ranges": [{"startIndex": 5, "endIndex": 9}]}}}}],
            "comments": [{"commentId": "c", "anchorId": "a", "headPost": {"author": {}, "content": "x"}}]}
        self.assertEqual(anchored_comments(resp)[0]["anchored"], "WORD")

    def test_a_comment_on_changed_text_has_no_place(self):
        drive = FakeDrive()
        drive.create("t", "First line\n\nAn ALPHA second\n", None)
        drive.comment_in_ui("doc-1", "ALPHA", "why alpha?")
        before = anchored_comments(drive.get_doc("doc-1", comments=True))
        drive.update("doc-1", "First line\n\nAn OMEGA second\n")
        self.assertEqual(carry_comments(drive, "doc-1", before), {"carried": 0, "unplaced": ["ALPHA"], "undeleted": 0})


class Writes(_WithDoc):
    """push and sync through `write_doc`: edits where the diff allows, the whole replace with the comments carried
    where it does not, and the guard on the Doc's revision."""

    def setUp(self):
        super().setUp()
        self.run_cmd("init", str(self.md))
        self.drive.calls.clear()

    def edit_local(self, old, new):
        self.md.write_text(self.md.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")

    def pushed(self, command="push"):
        code, out, err = self.run_cmd(command, str(self.md), "--json")
        self.assertEqual(err, "")
        return code, json.loads(out)

    def test_lines_put_before_the_first_paragraph_each_take_their_own_style(self):
        """PT-056: before the first paragraph each new line inherits from the one put in just before it, not from
        the Doc's first paragraph; a heading put in second made the paragraph put in first a heading."""
        for old, new in (
                ("- item b\n\nPara 1.\n", "Para 1. edited\n\n## Head renamed\n\n- item b\n\nPara 1.\n"),
                ("Para 1.\n", "Intro.\n\n## New head\n\nPara 1.\n"),
                ("## Head\n\nPara 1.\n", "## First\n\nIntro.\n\n## Head\n\nPara 1.\n"),
                ("## Head\n\nPara 1.\n", "### Sub\n\n## First\n\nIntro.\n\n## Head\n\nPara 1.\n"),
                ("- item a\n\nPara 1.\n", "Intro.\n\n- item x\n- item a\n\nPara 1.\n"),  # right before too
                ("First.\n", "New0.\n\n1. New1\n\nFirst.\n"),  # after a fresh list, which `_fresh_run` writes
                ("* First\n", "- [ ] New0\n\nNew1.\n\n* First\n")):  # the whole replace before PT-056
            with self.subTest(new=new):
                state_path(self.md).unlink()
                self.md.write_text(old, encoding="utf-8")
                self.drive = FakeDrive()
                self.run_cmd("init", str(self.md))
                self.md.write_text(new, encoding="utf-8")
                code, obj = self.pushed()
                self.assertEqual((code, obj["write"], obj["converter_diff"]), (EXIT_OK, "edits", ""), obj)
                self.assertEqual(normalize(self.drive.docs["doc-1"]), new)

    def test_an_edits_only_file_refuses_the_whole_replace_and_one_run_may_allow_it(self):
        self.edit_local("- [ ] T-002", "- [x] T-002")  # a tick: no request sets one, so the whole replace
        before = self.drive.docs["doc-1"]
        code, out, err = self.run_cmd("push", str(self.md), "--edits-only", "--json")
        obj = json.loads(out)
        self.assertEqual((code, obj["reason"], obj["why"], obj["pushed"]), (EXIT_MOVED, "refused_replace", "tick",
                                                                           False), obj)
        self.assertIn("--replace", obj["message"])
        self.assertEqual(self.drive.docs["doc-1"], before)
        self.assertNotIn("update", self.drive.calls)
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertTrue(state["edits_only"])  # remembered, and the last sync's texts untouched
        self.assertIn("- [ ] T-002", state["local"])
        code, obj = self.pushed("sync")  # the option not given again
        self.assertEqual((code, obj["reason"]), (EXIT_MOVED, "refused_replace"), obj)
        self.drive.calls.clear()
        code, out, err = self.run_cmd("push", str(self.md), "--dry-run", "--json")  # a dry run says the same
        obj = json.loads(out)
        self.assertEqual((code, obj["reason"], obj["why"]), (EXIT_MOVED, "refused_replace", "tick"), obj)
        self.assertNotIn("batch_update", self.drive.calls)
        code, out, err = self.run_cmd("push", str(self.md), "--dry-run", "--replace", "--json")
        obj = json.loads(out)
        self.assertEqual((code, obj["reason"], obj["write"], obj["pushed"]), (EXIT_OK, "pushed", "replace", False))
        self.drive.edit_in_ui("doc-1", "Last synced: 2026-10-21", "Last synced: today")  # a sync merges the file
        code, obj = self.pushed("sync")                                                 # before its push is refused
        self.assertEqual((code, obj["reason"], obj["written"]), (EXIT_MOVED, "refused_replace", True), obj)
        self.assertIn("Last synced: today", self.md.read_text(encoding="utf-8"))
        code, obj = self.pushed("sync")  # and the next one tries again from the same state
        self.assertEqual((code, obj["reason"]), (EXIT_MOVED, "refused_replace"), obj)
        self.drive.edit_in_ui("doc-1", "Last synced: today", "Last synced: 2026-10-21")
        self.edit_local("Last synced: today", "Last synced: 2026-10-21")
        self.edit_local("Call the vendor", "Phone the vendor")  # a change edits can write, beside one they cannot
        self.assertEqual(self.pushed()[1]["reason"], "refused_replace")
        code, out, err = self.run_cmd("push", str(self.md), "--replace", "--json")
        obj = json.loads(out)
        self.assertEqual((code, obj["write"], obj["why"]), (EXIT_OK, "replace", "tick"), obj)
        self.assertIn("- [x] T-002 Phone the vendor", self.drive.docs["doc-1"])
        self.edit_local("Phone the vendor", "Ring the vendor")
        code, obj = self.pushed()
        self.assertEqual((code, obj["write"]), (EXIT_OK, "edits"), obj)  # still edits-only, and edits suffice

    def test_edits_only_is_remembered_by_a_command_that_writes_nothing(self):
        code, obj = self.pushed()
        self.assertEqual(obj["reason"], "nothing_to_push")
        self.run_cmd("push", str(self.md), "--edits-only", "--dry-run", "--json")  # a dry run keeps nothing
        self.assertNotIn("edits_only", json.loads(state_path(self.md).read_text(encoding="utf-8")))
        self.run_cmd("push", str(self.md), "--edits-only", "--json")  # nothing to push, the option still kept
        self.assertTrue(json.loads(state_path(self.md).read_text(encoding="utf-8"))["edits_only"])
        self.edit_local("- [ ] T-002", "- [x] T-002")
        self.assertEqual(self.pushed()[1]["reason"], "refused_replace")
        state_path(self.md).write_text(json.dumps({k: v for k, v in json.loads(state_path(self.md).read_text(
            encoding="utf-8")).items() if k != "edits_only"}), encoding="utf-8")
        self.edit_local("- [x] T-002", "- [ ] T-002")
        code, out, err = self.run_cmd("sync", str(self.md), "--edits-only", "--json")  # in sync, and kept
        self.assertEqual(json.loads(out)["reason"], "in_sync")
        self.assertTrue(json.loads(state_path(self.md).read_text(encoding="utf-8"))["edits_only"])

    def test_a_fresh_nested_list_and_a_list_rewrite_reach_the_doc_as_the_file_has_them(self):
        self.edit_local("word.\n", "word.\n\n* one\n    * sub item\n* two\n\nAn end.\n")
        code, obj = self.pushed()
        self.assertEqual((code, obj["write"], obj["converter_diff"]), (EXIT_OK, "edits", ""), obj)
        self.assertIn("* one\n    * sub item\n* two\n", self.drive.docs["doc-1"])
        # two changes in the one list, neither a line-by-line edit can make alone and one it can: one rewrite
        self.edit_local("* one\n    * sub item\n* two\n", "* one changed\n* sub\n* two\n    * child\n")
        code, obj = self.pushed()
        self.assertEqual((code, obj["write"], obj["converter_diff"]), (EXIT_OK, "edits", ""), obj)
        self.assertIn("word.\n\n* one changed\n* sub\n* two\n    * child\n\nAn end.\n", self.drive.docs["doc-1"])
        self.edit_local("* one changed\n* sub\n", "* one changed\n    * kid one\n* sub\n    * kid two\n")
        code, obj = self.pushed()  # a child under each of two items: two stretches the edits cannot make
        self.assertEqual((code, obj["write"], obj["converter_diff"]), (EXIT_OK, "edits", ""), obj)
        self.assertIn("* one changed\n    * kid one\n* sub\n    * kid two\n* two\n    * child\n",
                      self.drive.docs["doc-1"])

    def test_edits_beside_a_table_and_a_rule_leave_them_alone_and_a_changed_table_is_a_replace(self):
        table = "| a | b |\n| --- | --- |\n| 1 | 2 |\n"
        self.edit_local("word.\n", "word.\n\n" + table + "\nAfter the table.\n\n---\n\nThe end.\n")
        code, obj = self.pushed()  # the table and the rule arrive by a whole replace
        self.assertEqual((code, obj["write"], obj["why"]), (EXIT_OK, "replace", "structure"), obj)
        self.run_cmd("push", str(self.md), "--edits-only", "--json")
        # FakeDoc fails the test on any request that touches a sealed block
        for old, new in (("word.\n", "word, edited.\n"),                      # the paragraph before the table
                         ("After the table.", "After it."),                 # between the table and the rule
                         ("- [ ] T-001", "- [ ] T-001 reworded"),               # far from both
                         ("edited.\n", "edited.\n\nOne more paragraph.\n"),     # added before the table's blank line
                         ("The end.\n", "The end.\n\nAnd after it.\n"),         # added at the end, past the rule
                         ("\nOne more paragraph.\n", "")):                      # and removed again
            self.edit_local(old, new)
            code, obj = self.pushed()
            self.assertEqual((code, obj.get("write"), obj.get("converter_diff")), (EXIT_OK, "edits", ""), (old, obj))
            self.assertIn(table + "\nAfter", self.drive.docs["doc-1"])
            self.assertIn("\n---\n", self.drive.docs["doc-1"])
        self.assertEqual(normalize(self.drive.docs["doc-1"]), self.md.read_text(encoding="utf-8"))
        for old, new in (("| 1 | 2 |", "| 1 | 3 |"),                 # a cell changed
                         (table + "\n", ""),                          # the table removed
                         ("\n---\n", "\n---\n\n> a quote\n"),          # a block added
                         ("After it.\n\n", "")):                 # the one paragraph between two blocks removed
            text = self.md.read_text(encoding="utf-8")
            self.edit_local(old, new)
            code, obj = self.pushed()
            self.assertEqual((code, obj["reason"]), (EXIT_MOVED, "refused_replace"), (old, obj))
            self.assertIn(obj["why"], ("structure", "blank", "layout"), (old, obj))
            self.md.write_text(text, encoding="utf-8")
        self.edit_local("| 1 | 2 |", "| 1 | 3 |")
        code, out, _ = self.run_cmd("push", str(self.md), "--replace", "--json")
        self.assertEqual((code, json.loads(out)["write"]), (EXIT_OK, "replace"))
        self.assertIn("| 1 | 3 |", self.drive.docs["doc-1"])

    def test_a_paragraph_added_after_a_table_with_a_list_rewrite_below_it_is_not_dropped(self):
        """PT-055's gate: the added paragraph was placed off the block, then lost to the list rewrite beside it, the
        push reporting edits. Either both reach the Doc or the push is a whole replace."""
        table = "| a |\n| --- |\n| 1 |\n"
        self.md.write_text(table + "\n* one\n* two\n* three\n\nZ.\n", encoding="utf-8")
        self.run_cmd("push", str(self.md), "--json")
        for new in (table + "\nNew para.\n\n* one\n* two\n    * three\n\nZ.\n",
                    table + "\n1. two\n\nPara.\n\n* one\n* two\n    * three\n\nZ.\n"):
            self.md.write_text(new, encoding="utf-8")
            code, obj = self.pushed()
            self.assertEqual((code, obj["converter_diff"]), (EXIT_OK, ""), obj)
            self.assertEqual(normalize(self.drive.docs["doc-1"]), new)

    def test_a_resolved_line_is_an_open_box_to_the_edit_path(self):
        # the push that resolves a task: the Doc keeps its open box, the file its [-] (PT-036)
        self.edit_local("- [ ] T-002", "- [-] T-002")
        code, obj = self.pushed()
        self.assertEqual((code, obj["write"]), (EXIT_OK, "edits"), obj)
        self.assertIn("- [ ] T-002 Call the vendor", self.drive.docs["doc-1"])
        self.assertIn("-- [-] T-002", obj["converter_diff"])  # the export answers [ ]; `pull --force` would reopen it
        self.assertIn("- [-] T-002", json.loads(state_path(self.md).read_text(encoding="utf-8"))["local"])
        # an edit of the resolved line's text, and an edit elsewhere with the line present: edits, not a replace
        self.edit_local("Call the vendor", "Phone the vendor")
        code, obj = self.pushed()
        self.assertEqual((code, obj["write"]), (EXIT_OK, "edits"), obj)
        self.assertIn("- [ ] T-002 Phone the vendor", self.drive.docs["doc-1"])
        self.edit_local("T-001 ", "T-001 Renamed ")
        code, obj = self.pushed()
        self.assertEqual((code, obj["write"]), (EXIT_OK, "edits"), obj)
        code, obj = self.pushed("sync")
        self.assertEqual((code, obj["reason"]), (EXIT_OK, "in_sync"))
        self.assertIn("- [-] T-002 Phone the vendor", self.md.read_text(encoding="utf-8"))

    def test_a_text_edit_is_pushed_as_edits_and_the_doc_reads_back_the_same(self):
        self.drive.comment_in_ui("doc-1", "vendor", "which one?")
        self.edit_local("Call the vendor", "Phone the vendor")
        self.edit_local("## Notes", "## Notes\n\nA new paragraph.")
        code, out, err = self.run_cmd("push", str(self.md))
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn("pushed https://docs.google.com/document/d/doc-1/edit by 8 edits", out)
        # the settled read, whose `documents.get` counts the suggestions and takes the plan; the settled read after
        self.assertEqual(self.drive.calls, ["export", "get_doc", "export", "batch_update", "export", "get_doc",
                                            "export"])
        self.assertIn("- [ ] T-002 Phone the vendor (due 2026-10-24)\n", self.drive.docs["doc-1"])
        self.assertIn("## Notes\n\nA new paragraph.\n\nPlain paragraph", self.drive.docs["doc-1"])
        self.assertEqual(self.drive.comments["doc-1"][0]["anchored"], "vendor")  # untouched: still anchored
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual(state["snapshot"], state["local"])

    def test_a_whole_replace_sends_the_files_form_so_a_loose_doc_list_ends_there(self):
        # PT-037: Google exports a loose list with a blank after every item; a replace that sent the Doc's form
        # imported the list loose again, so every later push was a replace (`structure`) for good
        loose = re.sub(r"(- \[[^\n]*\n)(?=- \[)", r"\1\n", self.drive.docs["doc-1"])
        self.assertGreater(loose.count("\n\n- ["), 2)
        self.drive.docs["doc-1"] = loose
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        state["snapshot"] = normalize(loose)
        state_path(self.md).write_text(json.dumps(state), encoding="utf-8")
        self.edit_local("- [ ] T-002", "- [x] T-002")
        self.edit_local("## Notes", "<!-- kept in the file -->\n\n## Notes")
        code, obj = self.pushed("sync")
        self.assertEqual((code, obj["write"]), (EXIT_OK, "replace"), obj)  # `blank`: the loose form around the tick
        self.assertNotIn("<!--", self.drive.sent)  # the file's form goes through doc_view, as init sends it
        self.assertEqual(self.drive.docs["doc-1"].count("\n\n- ["), 1)  # the file's one blank, before the list
        self.assertIn("- [x] T-002", self.drive.docs["doc-1"])
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual(state["snapshot"].count("\n\n- ["), 1)
        self.assertNotIn("\n\n- [", self.md.read_text(encoding="utf-8").split("- [", 1)[1])
        self.assertEqual(obj["converter_diff"], "")

    def test_a_tick_replaces_the_doc_and_carries_the_comments(self):
        self.drive.comment_in_ui("doc-1", "vendor", "which one?", author="Ann")
        self.drive.comment_in_ui("doc-1", "Done item", "really?", author="token user")
        self.edit_local("- [ ] T-002", "- [x] T-002")
        self.edit_local("T-003 Done item", "T-003 Finished item")
        code, out, err = self.run_cmd("sync", str(self.md), "--json")
        result = json.loads(out)
        self.assertEqual((code, result["write"], result["why"], result["carried"], result["unplaced"],
                          result["undeleted"]), (EXIT_OK, "replace", "tick", 1, ["Done item"], 1))  # Ann's orphan
        self.assertIn("by a whole replace (tick), 1 comments put back, 1 not placed", result["message"])
        self.assertIn("could not be put back", result["message"])
        self.assertEqual(self.drive.calls, ["export", "get_doc", "export", "export", "get_doc", "update", "get_doc",
                                            "insert_comment", "delete_comment", "export", "get_doc", "export"])
        self.assertEqual([(c["anchored"], c["author"]) for c in self.drive.comments["doc-1"]],
                         [(None, "Ann"), (None, "token user"), ("vendor", "token user")])

    def test_the_doc_moving_between_the_read_and_the_write_is_refused(self):
        self.edit_local("Call the vendor", "Phone the vendor")
        real = self.drive.get_doc

        def moved(doc_id, comments=False):
            doc = real(doc_id, comments)
            self.drive.revisions[doc_id] = self.drive.revisions.get(doc_id, 0) + 1
            return doc

        self.drive.get_doc = moved
        code, out, err = self.run_cmd("push", str(self.md))
        self.assertEqual(code, EXIT_MOVED)
        self.assertIn("push refused: the Doc changed while writing", err)

    def test_without_the_docs_api_the_push_replaces_as_before(self):
        self.drive.docs_api_enabled = False
        self.edit_local("Call the vendor", "Phone the vendor")
        code, out, err = self.run_cmd("push", str(self.md), "--json")
        result = json.loads(out)
        self.assertEqual((code, result["write"], result["why"]), (EXIT_OK, "replace", "docs_api"))
        # each `documents.get` is refused; two exports that agree are then the settled read, the guard export
        # stands before the replace
        self.assertEqual(self.drive.calls, ["export", "get_doc", "export", "get_doc", "export", "update", "export",
                                            "get_doc", "export"])
        self.assertEqual(result["suggestions"], None)  # unchecked, and the warning says what that costs a push
        self.assertTrue(result["warnings"][0].endswith("; a whole replace drops any"), result["warnings"])

    def test_write_doc_reports_edits_or_the_replace(self):
        text = (FIXTURES / "04-task-list.in.md").read_text(encoding="utf-8")
        old = normalize(self.drive.export("doc-1"))
        self.assertEqual(write_doc(self.drive, "doc-1", old, text.replace("## Notes", "## Remarks")),
                         {"write": "edits", "requests": 3})
        old = normalize(self.drive.export("doc-1"))
        self.assertEqual(write_doc(self.drive, "doc-1", old, text.replace("## Notes", "## Remarks\n\n---")),
                         {"write": "replace", "why": "structure", "carried": 0, "unplaced": [], "undeleted": 0})


class Version(unittest.TestCase):
    """`--version` and the one version string (PT-048)."""

    def test_version_prints_the_version_and_in_this_checkout_the_commit(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as e:
            main(["--version"])
        self.assertEqual(e.exception.code, 0)
        self.assertEqual(out.getvalue(), version_string() + "\n")
        self.assertRegex(version_string(), r"^md2gdoc \d+\.\d+\.\d+( \([0-9a-f]{7,} \d{4}-\d{2}-\d{2}\))?$")

    def test_pyproject_reads_the_version_from_the_script(self):
        import tomllib

        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertNotIn("version", project["project"])
        self.assertIn("version", project["project"]["dynamic"])
        self.assertEqual(project["tool"]["hatch"]["version"]["path"], "md2gdoc.py")
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")

    def test_a_copy_in_another_repository_tracked_or_not_reports_no_commit(self):
        import shutil
        import subprocess

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@example.com",
                   "-c", "commit.gpgsign=false"]
            subprocess.run([*git, "init", "-q"], check=True)
            shutil.copy(ROOT / "md2gdoc.py", repo / "md2gdoc.py")
            (repo / "pyproject.toml").write_text('[project]\nname = "docs"\n', encoding="utf-8")
            for tracked in (False, True):
                if tracked:
                    subprocess.run([*git, "add", "."], check=True)
                    subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
                out = subprocess.run([sys.executable, str(repo / "md2gdoc.py"), "--version"], capture_output=True,
                                     text=True, check=True).stdout
                self.assertEqual(out, f"md2gdoc {__version__}\n", tracked)
