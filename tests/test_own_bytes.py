"""What md2gdoc writes to an md beyond the edit (PT-066 plan step 8): a write changes only the lines whose text
changed, every other line keeping its own line end (CRLF, LF or a lone CR); a footer under an md that ends in an open
code block or HTML comment is read and sent apart from it; everything above the footer deleted is one delete, once a
live run proves it. On the model of a gdoc (tests/test_docmodel.py); nothing calls Google."""

import contextlib
import io
import random
import re
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")) if p not in sys.path]

import md2gdoc  # noqa: E402
import test_cli as C  # noqa: E402
import test_docmodel as D  # noqa: E402
import test_writer as W  # noqa: E402

HEADING = "## " + md2gdoc.FOOTER_LABEL  # the md's label line (PT-059)
LABEL = HEADING.encode()


def above(raw: bytes) -> bytes:
    """A file's bytes above its footer's label, the heading or, in a file of rules 1, the old paragraph (PT-059), the
    footer's blank line left out."""
    label = LABEL if LABEL in raw else md2gdoc.FOOTER_LABEL_OLD.encode()
    if label not in raw:
        return raw
    return re.sub(rb"(\r\n|\r|\n)(\r\n|\r|\n)\Z", rb"\1", raw[:raw.index(label)])


def usual(raw: bytes) -> bytes:
    ends = re.findall(rb"\r\n|\r|\n", raw)
    return max(dict.fromkeys(ends), key=ends.count) if ends else b"\n"


def with_ends(text: str, r: random.Random, kinds, final: bool, bom: bool) -> bytes:
    """A text with a line end of `kinds` drawn for each line, with or without the last one."""
    out, ls = [], text.split("\n")
    for k, line in enumerate(ls):
        end = r.choice(kinds)
        if not line and end == "\n" and out and out[-1].endswith("\r"):
            end = "\r"  # else the two would read as one CRLF
        out.append(line + (end if final or k < len(ls) - 1 else ""))
    return (("﻿" if bom else "") + "".join(out)).encode()


def generated(seed: int) -> tuple[bytes, list[str]]:
    """A file of paragraphs, lists and code blocks, each line with words of its own, and its paragraphs' first
    words."""
    r = random.Random(seed)
    blocks, paras = [], []
    for n in range(r.randint(3, 6)):
        kind = r.choice(("para", "para", "list", "code")) if n else "para"
        w = [f"w{seed}x{n}y{k}" for k in range(3)]
        if kind == "para":
            paras.append(w[0])
            blocks.append(f"{w[0]} alpha line.")
        elif kind == "list":
            blocks.append("\n".join(f"- {x}" for x in w))
        else:
            blocks.append("```\n" + "\n".join(w) + "\n```")
    if seed % 10 == 0:  # a long file whose lines repeat, past the length at which difflib drops such a line
        blocks, paras = [blocks[0], "\n".join(f"- row {k % 7}" for k in range(250))], paras[:1]
    blocks.append("The last paragraph.")
    kinds = (("\r\n", "\n"), ("\r\n", "\n", "\r"), ("\r",), ("\r\n",), ("\n",), ("\r", "\n"))[seed % 6]
    return with_ends("\n\n".join(blocks), r, kinds, r.random() < 0.8, r.random() < 0.2), paras


class Folder(W.Folder):
    def started(self, raw: bytes, *argv) -> W.ImportingDrive:
        """The file's bytes, its gdoc made by `init`, Google's import as the model reads it."""
        self.md.write_bytes(raw)
        md2gdoc.state_path(self.md).unlink(missing_ok=True)
        drive = W.ImportingDrive(D.Doc.parse("x\n", exact=False))
        code, _, err = self.run(drive, "init", *argv)
        assert code == 0, err
        return drive


def in_gdoc(drive, old: str, new: str) -> None:
    """A person types `new` over a word in the gdoc, all but its first letter, which `new` keeps."""
    assert old[0] == new[0]
    at, p = next((at, p) for at, p, _, _ in drive.doc.located()[0] if old in p.text)
    a = at + p.text.index(old) + 1
    drive.doc.apply([{"insertText": {"location": {"index": a}, "text": new[1:]}},
                     {"deleteContentRange": {"range": {"startIndex": a + len(new) - 1,
                                                       "endIndex": a + len(new) + len(old) - 2}}}])


def add_in_gdoc(drive, after: str, text: str) -> None:
    """A person adds a paragraph after the one that holds `after`."""
    at, p = next((at, p) for at, p, _, _ in drive.doc.located()[0] if after in p.text)
    drive.doc.apply([{"insertText": {"location": {"index": at + len(p.text) - 1}, "text": "\n\n" + text}}])


class LineEnds(unittest.TestCase):
    def setUp(self):
        self.f = Folder()
        self.addCleanup(self.f.close)

    def test_generated_files_through_init_sync_both_ways_and_pull(self):
        """120 files of CRLF, LF and lone CR line ends in every mix, 12 of them long with lines that repeat, with and
        without a last line end and a byte order mark, with and without the footer: each line the edit did not change
        keeps its bytes."""
        for seed in range(120):
            raw, paras = generated(seed)
            for argv in ((), ("--no-footer",)):
                with self.subTest(seed=seed, argv=argv):
                    drive = self.f.started(raw, *argv)
                    ended = argv or raw.endswith((b"\r", b"\n"))
                    whole = raw if ended else raw + usual(raw)  # a footer under a file with no last line end
                    self.assertEqual(above(self.f.md.read_bytes()), whole, "init")
                    if not argv:
                        foot = self.f.md.read_bytes()[self.f.md.read_bytes().index(LABEL):]
                        self.assertEqual(set(re.findall(rb"\r\n|\r|\n", foot)), {usual(raw)})
                    old = random.Random(seed).choice(paras)
                    new = old[0] + "QQ" + old[1:]
                    in_gdoc(drive, old, new)
                    want = whole.replace(old.encode(), new.encode())
                    code, _, err = self.f.run(drive, "pull" if seed % 2 else "sync")
                    self.assertEqual((code, above(self.f.md.read_bytes())), (0, want), err)
                    edited = self.f.md.read_bytes().replace(b"The last", b"The very last").replace(
                        new.encode() + b" alpha", new.encode() + b" beta")
                    self.f.md.write_bytes(edited)
                    code, out, err = self.f.run(drive, "sync")
                    self.assertEqual((code, above(self.f.md.read_bytes())), (0, above(edited)), err)
                    self.assertIn("requests", out)
                    before, calls = self.f.files(), len(drive.calls)
                    self.assertEqual(self.f.run(drive, "sync")[0], 0)
                    self.assertEqual((self.f.files(), [c for c in drive.calls[calls:] if c in W.WRITES]), (before, []))
                    if seed % 10 == 0:  # two edits with the long list between them, one of them a new paragraph
                        was = self.f.md.read_bytes()
                        add_in_gdoc(drive, paras[0][1:], "Added here.")
                        in_gdoc(drive, "very", "vary")
                        self.assertEqual(self.f.run(drive, "sync")[0], 0)
                        got = self.f.md.read_bytes()
                        self.assertIn(b"Added here.", got)
                        self.assertEqual(got[got.index(b"- row"):got.index(b"The vary")],
                                         was[was.index(b"- row"):was.index(b"The very")])

    def test_lines_that_repeat_between_two_edits(self):
        """260 rows of 20 texts between a paragraph added and a word changed: difflib, as `SequenceMatcher` is by
        default, takes a line that often there for no anchor, and gave 123 of the rows another line end."""
        r = random.Random(3)
        text = "Alpha one.\n\n" + "\n".join(f"- row {k % 20}" for k in range(260)) + "\n\nOmega last."
        raw = with_ends(text, r, ("\r\n", "\n"), True, False)
        for command in ("sync", "pull"):
            with self.subTest(command):
                drive = self.f.started(raw, "--no-footer")
                add_in_gdoc(drive, "Alpha", "Added here.")
                in_gdoc(drive, "Omega", "Over")
                self.assertEqual(self.f.run(drive, command)[0], 0)
                got = self.f.md.read_bytes()
                rows = raw[raw.index(b"- row"):raw.index(b"Omega")]
                self.assertEqual(got[got.index(b"- row"):got.index(b"Over")], rows)

    def test_the_lines_kept_are_the_most_there_can_be(self):
        """`_kept` against the longest common subsequence, on 1,000 pairs of texts whose lines repeat; and past its
        bounds still pairs of equal lines in order."""
        def longest(a: list, b: list) -> int:
            row = [0] * (len(b) + 1)
            for x in a:
                new = [0]
                for n, y in enumerate(b):
                    new.append(row[n] + 1 if x == y else max(new[-1], row[n + 1]))
                row = new
            return row[-1]

        for seed in range(1000):
            r = random.Random(seed)
            a, b = ([r.choice("abc" + "defgh" * (seed % 2)) for _ in range(r.randint(0, 14))] for _ in range(2))
            for changed, steps in ((1000, 2_000_000), (2, 2_000_000), (2, 0)):
                with mock.patch.multiple(md2gdoc, MOST_CHANGED=changed, MOST_STEPS=steps):
                    pairs = md2gdoc._kept(a, b)
                self.assertTrue(all(a[i] == b[j] for i, j in pairs), seed)
                self.assertTrue(all(x[0] < y[0] and x[1] < y[1] for x, y in zip(pairs, pairs[1:])), seed)
                if changed == 1000:
                    self.assertEqual(len(pairs), longest(a, b), seed)

    def test_a_long_file_is_written_in_bounded_time(self):
        """10,000 lines, the kinds that make a diff slow: about half a second each where this was written."""
        n = 10_000
        rows = [f"row {k % 100}" for k in range(n)]
        for name, a, b in (("equal, half deleted", ["same"] * n, ["same"] * (n // 2)),
                           ("blank, every line changed", [""] * n, ["x"] * n),
                           ("rows, every line changed", rows, [x + "!" for x in rows]),
                           ("rows, in another order", rows, random.Random(1).sample(rows, n))):
            with self.subTest(name):
                old = "".join(x + ("\r\n" if k % 3 else "\n") for k, x in enumerate(a))
                began = time.monotonic()
                got = md2gdoc.own_lines(old, "\n".join(b) + "\n")
                self.assertLess(time.monotonic() - began, 20)
                self.assertEqual(got.replace("\r\n", "\n"), "\n".join(b) + "\n")

    def test_a_footer_under_a_last_line_with_no_line_end(self):
        """A file with no footer, its last line with no line end: the label is a paragraph of its own, whatever the
        last line is, by `init`, and by the `sync` or `push` of a file whose footer a person deleted."""
        fence = "```"
        for name, last in (("paragraph", "Beta two."), ("list item", "- a\n- b"), ("code", f"{fence}\nx = 1\n{fence}")):
            text = f"Alpha one.\n\nGamma.\n\n{last}"
            for command in ("init", "sync", "push"):
                with self.subTest(name, command=command):
                    drive = self.f.started(text.encode())
                    if command != "init":
                        self.f.md.write_bytes(text.replace("Alpha", "Aleph").encode())
                        code, _, err = self.f.run(drive, command)
                        self.assertEqual(code, 0, err)
                        self.assertIn("Aleph", drive.doc.export())
                    if command != "push":  # `push` writes no file
                        self.assertIn(last + "\n\n" + HEADING + "\n\n* ", self.f.md.read_text())
                    self.assertTrue(md2gdoc._ends_in_footer(md2gdoc.units(drive.doc.export())[0]), drive.doc.export())

    def test_a_line_the_gdoc_adds_takes_the_usual_line_end(self):
        drive = self.f.started(b"Alpha one.\r\n\r\nBeta two.\n\r\nGamma three.\r\n", "--no-footer")
        add_in_gdoc(drive, "Beta", "Added here.")
        self.assertEqual(self.f.run(drive, "sync")[0], 0)
        self.assertEqual(self.f.md.read_bytes(),
                         b"Alpha one.\r\n\r\nBeta two.\n\r\nAdded here.\r\n\r\nGamma three.\r\n")

    def test_a_line_the_gdoc_adds_after_a_last_line_with_no_end(self):
        """The old last line had no line end; it gets one, else the new line would be joined to it."""
        drive = self.f.started(b"Alpha one.\r\n\r\nBeta two.", "--no-footer")
        add_in_gdoc(drive, "Beta", "Added here.")
        self.assertEqual(self.f.run(drive, "sync")[0], 0)
        self.assertEqual(self.f.md.read_bytes().rstrip(b"\r\n"), b"Alpha one.\r\n\r\nBeta two.\r\n\r\nAdded here.")

    def test_a_conflict_s_markers(self):
        drive = self.f.started(b"Alpha one.\r\n\r\nBeta two.\n\nGamma three.\r\rDelta four.\r\n")
        in_gdoc(drive, "Beta", "BOTHER")
        self.f.md.write_bytes(self.f.md.read_bytes().replace(b"Beta", b"Mine"))
        self.assertEqual(self.f.run(drive, "sync")[0], 2)
        got = above(self.f.md.read_bytes())
        self.assertTrue(got.startswith(b"Alpha one.\r\n\r\n<<<<<<< "), got)
        self.assertTrue(got.endswith(b"Gamma three.\r\rDelta four.\r\n"), got)
        self.assertIn(b"Mine two.\n", got)

    def test_a_refusal_by_google_puts_the_bytes_back(self):
        drive = self.f.started(b"Alpha one.\r\n\r\nBeta two.\n\nGamma three.\r\rDelta four.\r\n")
        in_gdoc(drive, "Beta", "BOTHER")
        mine = self.f.md.read_bytes().replace(b"Gamma", b"Mine")
        self.f.md.write_bytes(mine)

        def refuse(*_):
            raise W.HttpError(400, "Invalid requests")

        with mock.patch.object(drive, "batch_update", refuse):
            self.assertEqual(self.f.run(drive, "sync")[0], 3)
        self.assertEqual(self.f.md.read_bytes(), mine)

    def test_a_file_group(self):
        """Two files of one gdoc, each with its own line ends: the edited one changes in its line alone, the other not
        at all."""
        first, second = b"Alpha one.\r\n\r\nBeta two.\n\r\nEnd one.\r\n", b"Gamma three.\r\rDelta four.\n\nEnd two.\n"
        other = self.f.md.with_name("other.md")
        other.write_bytes(second)
        drive = self.f.started(first, str(other))
        self.assertEqual((above(self.f.md.read_bytes()), above(other.read_bytes())), (first, second))
        kept = self.f.md.read_bytes()
        in_gdoc(drive, "Delta", "DOTHER")
        self.assertEqual(self.f.run(drive, "sync")[0], 0)
        self.assertEqual(above(other.read_bytes()), second.replace(b"Delta", b"DOTHER"))
        self.assertEqual(self.f.md.read_bytes(), kept)

    def test_the_frozen_paths_of_release_0_1_0(self):
        """A state file of rules 1, `TAKE_OVER` off: the line ends are kept there too."""
        raw = b"Alpha one.\r\n\r\nBeta two.\n\r\nGamma three.\r\n"
        self.f.md.write_bytes(raw)
        drive = C.FakeDrive()
        with mock.patch.object(md2gdoc, "TAKE_OVER", False), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.f.run(drive, "init")[0], 0)
            self.assertEqual(self.f.state()["rules"], md2gdoc.RULES)
            self.assertEqual(above(self.f.md.read_bytes()), raw)
            drive.docs["doc-1"] = drive.docs["doc-1"].replace("Beta", "OTHER")
            drive.versions["doc-1"] += 1
            self.assertEqual(self.f.run(drive, "sync")[0], 0)
            self.assertEqual(above(self.f.md.read_bytes()), raw.replace(b"Beta", b"OTHER"))

    def test_write_md_alone(self):
        for old, text, want in (
                (b"", "a\nb\n", b"a\nb\n"), (b"", "", b""), (b"a\r\nb\n", "a\nb\n", b"a\r\nb\n"),
                (b"a\rb\r", "a\nc\n", b"a\rc\r"), (b"a\r\nb", "a\nb", b"a\r\nb"),
                (b"a\r\nb", "a\nb\nc\n", b"a\r\nb\r\nc\r\n"), (b"a\r\nb\r\n", "a\nb", b"a\r\nb"),
                ("﻿a\r\n".encode(), "﻿b\n", "﻿b\r\n".encode()),
                (b"a\rb\n\nc\n", "a\n\nc\n", b"a\r\rc\n")):  # a kept CR, then a kept empty line: still two ends
            with self.subTest(old=old, text=text):
                self.f.md.write_bytes(old)
                md2gdoc.write_md(self.f.md, text)
                self.assertEqual(self.f.md.read_bytes(), want)


OPEN = {"code": "Alpha one.\n\n```python\nx = 1\n", "long fence": "Alpha one.\n\n````\n```\nx = 1\n```\n",
        "tildes": "Alpha one.\n\n~~~\nx = 1\n"}


class AnOpenBlockAboveTheFooter(unittest.TestCase):
    def setUp(self):
        self.f = Folder()
        self.addCleanup(self.f.close)

    def apart(self, drive) -> bool:
        return md2gdoc._ends_in_footer(md2gdoc.units(drive.doc.export())[0])

    def test_the_footer_stands_apart(self):
        for name, text in OPEN.items():
            with self.subTest(name):
                drive = self.f.started(text.encode())
                md = self.f.md.read_text()
                self.assertTrue(md.startswith(text + "\n" + HEADING), md)  # nothing closes it in the md
                self.assertTrue(self.apart(drive), drive.doc.export())
                self.assertIn("in sync", self.f.run(drive, "sync")[1])
                for old, new in (("x = 1", "x = 2"), ("Alpha", "Beta")):
                    self.f.md.write_text(self.f.md.read_text().replace(old, new))
                    code, out, err = self.f.run(drive, "sync")
                    self.assertEqual(code, 0, err)
                    self.assertIn("requests", out)
                    self.assertIn(new, drive.doc.export())
                    self.assertTrue(self.apart(drive))
                    self.assertIn("in sync", self.f.run(drive, "sync")[1])
                in_gdoc(drive, "Beta", "BETA")
                self.assertEqual(self.f.run(drive, "sync")[0], 0)
                got = self.f.md.read_text()
                self.assertEqual(got[:got.index(HEADING)],
                                 text.replace("x = 1", "x = 2").replace("Alpha", "BETA") + "\n")
                self.assertEqual(self.f.run(drive, "sync", "--replace")[0], 0)
                self.assertTrue(self.apart(drive))

    def test_the_text_sent(self):
        footer = [md2gdoc.FOOTER_MARK + "2026", "`a.md`", "https://docs.google.com/document/d/doc-1/edit"]
        for body, end in ((OPEN["code"], "```\n"), (OPEN["long fence"], "````\n"), (OPEN["tildes"], "~~~\n"),
                          ("A.\n\n<!-- b\n", "-->\n"), ("A.\n\n<pre>\nb\n", "</pre>\n"), ("A.\n\n```\nb\n```\n", ""),
                          ("A.\n", ""), ("- a\n\n  ```\n  b\n", ""), ("A.\n\n<!-- b -->\n", ""),
                          ("A.\n\n<script>\nb\n", "</script>\n"), ("A.\n\n<STYLE>\nb\n", "</style>\n"),
                          ("A.\n\n<textarea>\nb\n", "</textarea>\n"), ("A.\n\n<!DOCTYPE html\n", ">\n"),
                          ("A.\n\n<?php\nb\n", "?>\n"), ("A.\n\n<![CDATA[\nb\n", "]]>\n")):
            with self.subTest(body=body):
                self.assertEqual(md2gdoc.to_send(body, footer),  # under the old label (`sent_label`)
                                 md2gdoc.with_footer(body + end, md2gdoc.Footer(footer, 0)))
                self.assertEqual(md2gdoc.to_send(body, None), body)
                # the md's own footer, in the open block, found by this gdoc's link
                self.assertEqual(md2gdoc.split_footer(md2gdoc.with_footer(body, footer), "doc-1"), (body, footer))

    def refused_or_synced(self, drive, md: str, why: str) -> int:
        """An md edit synced: written, the md as the person left it and the next sync quiet; or refused, with the gdoc
        and the md as they were, and refused again."""
        self.f.md.write_text(md)
        gdoc, state = drive.doc.export(), self.f.state()
        top = md[:md.rindex(HEADING)]
        first, _, err = self.f.run(drive, "sync")
        left = self.f.md.read_text()
        if first == 0:
            self.assertEqual(left[:left.rindex(HEADING)], top, why)
            self.assertTrue(self.apart(drive), why)
            self.assertIn("in sync", self.f.run(drive, "sync")[1], why)
            return 0
        self.assertEqual((first, self.f.run(drive, "sync")[0]), (3, 3), f"{why}: {err}")
        self.assertEqual((self.f.md.read_text(), self.f.state(), drive.doc.export()), (md, state, gdoc), why)
        return 3

    def test_a_fence_typed_or_deleted_in_generated_files(self):
        """A fence put in, at the end or anywhere, with and without code under it or its closing one, or one taken out,
        so that most files' fences are open or unbalanced, in 120 files: never half a write, and never markers where
        the gdoc was not edited."""
        seen = {0: 0, 3: 0}
        for seed in range(120):
            r = random.Random(seed)
            raw, _ = generated(seed)
            body = re.sub(r"\r\n|\r", "\n", raw.decode().removeprefix("\ufeff")).rstrip("\n") + "\n"
            drive = self.f.started(body.encode())
            md = self.f.md.read_text()
            rows, foot = body.split("\n")[:-1], md[len(body):]
            fences = [k for k, x in enumerate(rows) if x == "```"]
            how = r.choice(("end", "end", "anywhere", "deleted" if fences else "end"))
            if how == "deleted":
                del rows[r.choice(fences)]
            else:
                at = len(rows) if how == "end" else r.randrange(len(rows) + 1)
                rows[at:at] = r.choice((["```"], ["", "```"], ["", "```py", "q = 1"], ["```", "q = 1"], ["", "~~~"],
                                          ["", "```", "q = 1", "```"]))
            code = self.refused_or_synced(drive, "\n".join(rows) + "\n" + foot, f"seed {seed}, {how}")
            seen[code] += 1
        self.assertGreater(min(seen.values()), 0, seen)

    def test_a_block_typed_one_line_at_a_time(self):
        """Synced while the block is open: refused, as no literal form has a closing line the person did not type. Once
        closed it is written in its literal form."""
        body = "Alpha one.\n\nBeta two.\n"
        drive = self.f.started(body.encode())
        foot = self.f.md.read_text()[len(body):]
        for typed in ("```\n", "\n```\n", "\n```py\n", "\n```py\nx = 1\n"):
            self.assertEqual(self.refused_or_synced(drive, body + typed + foot, typed), 3)
        self.assertEqual(self.refused_or_synced(drive, body + "\n```py\nx = 1\n```\n" + foot, "closed"), 0)
        self.assertIn("x \\= 1", drive.doc.export())

    def test_a_literal_block_s_closing_fence_deleted(self):
        """With a word of it changed the write is refused: the block is no literal form any more. Closed again, with the
        word changed, it is written."""
        body = "Alpha one.\n\nBeta two.\n"
        block = "\n```\nx = 1\ny = 2\n```\n"
        drive = self.f.started(body.encode())
        foot = self.f.md.read_text()[len(body):]
        self.assertEqual(self.refused_or_synced(drive, body + block + foot, "literal"), 0)
        self.assertIn("\\`\\`\\`", drive.doc.export())
        foot = self.f.md.read_text()[len(body + block):]
        self.assertEqual(self.refused_or_synced(drive, body + "\n```\nx = 9\ny = 2\n" + foot, "open"), 3)
        self.assertEqual(self.refused_or_synced(drive, body + block.replace("1", "9") + foot, "closed"), 0)

    def test_blank_lines_at_an_open_block_s_end(self):
        """They are the footer's, which no command reads: sent, they would stand in the gdoc's code block alone, and the
        next line added to the block would be refused."""
        self.assertEqual(md2gdoc.closed("A.\n\n```\nb\n\n\n"), "A.\n\n```\nb\n```\n")
        drive = self.f.started(b"Alpha one.\n\n```\nx = 1\n\n\n")
        md = self.f.md.read_text()
        added = "Alpha one.\n\n```\nx = 1\ny = 2\n\n" + md[md.index(HEADING):]
        self.assertEqual(self.refused_or_synced(drive, added, "a line added"), 0)

    def test_an_edit_that_opens_a_block(self):
        """CB-002 F15: the opening fence joined to the paragraph before it, so the closing one opens a block."""
        body = "A. ```py\nx\n```\n\nB.\n"
        self.assertEqual(md2gdoc.closed(body), body + "```\n")

    def test_one_of_two_rules_above_a_heading_deleted(self):
        """Which of two units that read the same was deleted no text tells. The last is taken for the one kept, as
        before the footer was matched apart: the other way round the change is refused."""
        drive = self.f.started(b"```\nx = 1\n```\n\n---\n\n---\n\n### Delta\n")
        self.f.md.write_text(self.f.md.read_text().replace("---\n\n", "", 1))
        code, _, err = self.f.run(drive, "sync")
        self.assertEqual((code, drive.doc.export().count("---")), (0, 1), err)

    def test_a_gdoc_that_holds_its_footer_in_the_block(self):
        """Written by an older md2gdoc: the footer found, not doubled, an edit still written, and a run given
        --replace puts it under the block."""
        with mock.patch.object(md2gdoc, "closed", lambda body: body):
            drive = self.f.started(OPEN["code"].encode())
        self.assertTrue(md2gdoc._footer_inside(drive.doc.export(), "doc-1"))
        self.assertIn("in sync", self.f.run(drive, "sync")[1])
        self.f.md.write_text(self.f.md.read_text().replace("x = 1", "x = 2"))
        code, out, err = self.f.run(drive, "sync")
        self.assertEqual(code, 0, err)
        for text in (self.f.md.read_text(), drive.doc.export()):
            self.assertIn("x = 2", text)
            self.assertEqual(text.count("Read-only Footer"), 1)  # the label, new in the md, old in the gdoc
        self.assertIn("in sync", self.f.run(drive, "sync")[1])
        self.f.md.write_text(self.f.md.read_text().replace("x = 2", "x = 3"))
        self.assertEqual(self.f.run(drive, "sync", "--replace")[0], 0)
        self.assertTrue(self.apart(drive))


class AnOpenBlockTakenOver(unittest.TestCase):
    """A take-over an older md2gdoc began on an md that ends in an open block. (What rules 1 send stays open: closed, a
    block of one line is sent as a paragraph of code, whose edit in the gdoc came back to the md without its fence.)"""

    def setUp(self):
        self.f = Folder()
        self.addCleanup(self.f.close)

    def test_a_take_over_an_older_md2gdoc_began(self):
        """Cut short right after it wrote the gdoc, the block not closed: the gdoc reads as the text it sent, so the
        next run finishes it. The footer stays in the block there, found and not doubled."""
        text = OPEN["code"]
        drive = W.ImportingDrive(D.Doc.parse("x\n", exact=False))
        self.f.md.write_bytes(text.encode())
        with mock.patch.object(md2gdoc, "closed", lambda body: body):
            with mock.patch.object(md2gdoc, "TAKE_OVER", False):
                self.assertEqual(self.f.run(drive, "init")[0], 0)
            self.assertEqual(self.f.state()["rules"], md2gdoc.RULES)
            update, export = drive.update, drive.export

            def cut(*args):
                drive.export = lambda doc_id: (_ for _ in ()).throw(ConnectionError("cut"))
                return update(*args)

            drive.update = cut
            with self.assertRaises(ConnectionError):
                self.f.run(drive, "sync", "--replace")  # the upgrade asked for (PT-089)
            drive.update, drive.export = update, export
        self.assertEqual(self.f.state()[md2gdoc.TAKING]["phase"], "write")
        self.assertTrue(md2gdoc._footer_inside(drive.doc.export(), "doc-1"))
        code, out, err = self.f.run(drive, "sync")
        self.assertEqual((code, self.f.state()["rules"]), (0, md2gdoc.RULES_B), err)
        self.assertNotIn("reads otherwise", err)
        self.assertEqual(drive.doc.export().count("Read-only Footer"), 1)
        self.assertIn("in sync", self.f.run(drive, "sync")[1])


PROVEN = md2gdoc.proven


def admitted(shape) -> bool:
    """`proven` as a live run that applied the delete would have it."""
    return shape[0] == "deleteContentRange" and shape[1].startswith("to the footer") or PROVEN(shape)


class EverythingAboveTheFooterDeleted(unittest.TestCase):
    TABLE = "| a | b |\n| --- | --- |\n| c | d |\n"
    BODIES = {"para": "Alpha.\n\nBeta.\n", "heading": "# Alpha\n\nBeta.\n\n- c\n", "quote": "> Alpha.\n\nBeta.\n",
              "empty": "```\nx\n```\n\nBeta.\n", "bullet": "* a\n* b\n\nBeta.\n", "para, table": f"Alpha.\n\n{TABLE}",
              "empty, table": f"{TABLE}\nBeta.\n"}

    def run_it(self, body: str) -> tuple:
        f = Folder()
        self.addCleanup(f.close)
        drive = f.started(body.encode())
        get, md = drive.doc.get(), f.md.read_bytes()
        f.md.write_bytes(md[md.rindex(LABEL):])
        del drive.batches[:]  # `init`'s own, which made the label the heading (PT-059): the sync's alone after
        return (*f.run(drive, "sync"), drive, f, get)

    def test_one_delete_once_proven(self):
        """The gdoc then is Google's import of the footer alone, five paragraphs; and the delete's shape, which a live
        run has to admit, is the one named here."""
        for name, body in self.BODIES.items():
            with self.subTest(name), mock.patch.object(md2gdoc, "proven", admitted):
                code, _, err, drive, f, get = self.run_it(body)
                self.assertEqual(code, 0, err)
                texts = [p.text for p in drive.doc.paras()]
                self.assertEqual((texts[0], len(texts)), (md2gdoc.FOOTER_LABEL + "\n", 5))  # the gdoc's label
                kind, _, table = name.partition(", ")
                self.assertEqual(md2gdoc.request_shapes(get, drive.batches[-1][-1:]), [
                    ("deleteContentRange", "to the footer" + (", a table in it" if table else ""), kind, "paras",
                     "edge", "plain", "")])
                self.assertIn("in sync", f.run(drive, "sync")[1])

    def test_not_sent_until_proven(self):
        """Sent by the fourth live run's G6 (both runs, as the model gave it) after a paragraph, a heading, a list and a
        paragraph with a table, so SHAPES holds those since; the others not: the writer's other ways, or a refusal
        that writes nothing. Every batch holds proven shapes alone."""
        self.assertEqual(sorted(k[1:3] for k in md2gdoc.SHAPES if k[1].startswith("to the footer")), [
            ("to the footer", "bullet"), ("to the footer", "heading"), ("to the footer", "para"),
            ("to the footer, a table in it", "para")])
        for name, body in self.BODIES.items():
            with self.subTest(name):
                code, _, err, drive, _, get = self.run_it(body)
                self.assertIn(code, (0, 3), err)
                self.assertEqual(code == 3, not drive.batches)
                for batch in drive.batches:
                    self.assertFalse([s for s in md2gdoc.request_shapes(get, batch) if not PROVEN(s)])

    def test_a_footer_s_words_in_the_md_s_own_text(self):
        """A copy of a footer in the md's text, with another gdoc's link, goes with the rest; the gdoc's own footer
        stays (its time moved on too: tests/test_misses.py, FT-003 F41)."""
        copy = md2gdoc.with_footer("Alpha.\n", [md2gdoc.FOOTER_MARK + "2020", "`b.md`",
                                                "https://docs.google.com/document/d/another/edit"])
        with mock.patch.object(md2gdoc, "proven", admitted):
            code, _, err, drive, _, _ = self.run_it(copy + "\nBeta.\n")
        self.assertEqual((code, len(list(drive.doc.paras()))), (0, 5), err)
        self.assertIn("doc-1", drive.doc.export())


if __name__ == "__main__":
    unittest.main()
