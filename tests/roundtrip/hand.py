#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "google-api-python-client",
#   "google-auth-oauthlib",
#   "google-auth-httplib2",
# ]
# ///
"""The edits a person makes in the Docs editor, for the round-trip record (PT-066, plan step 1).

This file is the only way a hand edit is run. `HAND_STEPS` in cases.py and `record.py hand` are frozen with the
recorder and superseded by STEPS here: several of those steps could not be run as written. This file is no part of
the frozen recorder, so each entry it stores carries this file's own sha256 beside the recorder's.

    tests/roundtrip/hand.py list                  the steps, their runs, the Docs they need and the Docs left
    tests/roundtrip/hand.py run H1 --calls CAP    run 1 of step H1 on the step's own case and layer, under the cap
                                                  CAP of calls to Google (record.py's ledger of calls, PT-080)
    tests/roundtrip/hand.py run H18 --run 2 --note "the block lost its frame" --calls CAP
    tests/roundtrip/hand.py dry                   every run of every step with no network and no person: the
                                                  answers come from the record, the entry goes to a temporary folder

What differs from `record.py hand`:

- A step done more than once is a list of runs, each with its own instructions; `--run N` picks one, and the entry
  holds `run` and `of_runs`. The same run stored a second time holds `again`.
- `--note TEXT` is stored with the entry. A question a step asks is asked at the terminal and its answer stored.
- The file and the Doc are kept until the step's last command: a step may go on after the first `sync` (an undo and
  a second `sync`, a change to the file and a `sync`, a `sync` while the person types).
- The footer comes from `init` without `--no-footer`; md2gdoc has no `sync --footer`.
- A step whose edit leaves something outside the Doc's body (a second tab, a header, a pending suggestion, a
  restored version) runs on a Doc of its own, created for the run and trashed after it. Every other raw-layer run
  uses the one reused hand Doc.
- Nothing a person brings in from outside is stored unseen: what is pasted comes from two files this command
  writes, the person chip and the file chip are dropped (DROPPED), and before an entry is stored every word of its
  exports, its files, the note and the answers that the step did not ask for is shown, to be confirmed free of a
  real name.
- After an entry is stored the record is packed again and the README's block written again.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import signal
import sys
import tempfile
import textwrap
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent)]

import cases as cases_mod  # noqa: E402
import record as rt  # noqa: E402

FRESH_NAME = "md2gdoc roundtrip hand, a Doc of its own"
TYPING_HEAD_START = 6  # seconds between Enter and the `sync` of a run made while the person types

# What the frozen steps asked for and no step here does, with the reason.
DROPPED = (
    "H12, a person chip and a file chip: each puts a real person's name and address, or a real file's title, in "
    "the Doc and its export, and no mask of the recorder's knows them; the date chip, the link chip and the "
    "dropdown stay",
    "H11, text copied from a web page and from a code editor of the person's choice: what is pasted is now the two "
    "files this command writes, so that nothing of the person's own reaches the record",
    "H22 and H20, `so that the whole Doc is replaced`: no flag of md2gdoc's asks for a whole replace, so the step "
    "changes the file and the entry holds how `sync` wrote the Doc",
)

PASTE_HTML = """<!doctype html>
<meta charset="utf-8"><title>md2gdoc roundtrip paste</title>
<p>PASTE rich with a <a href="https://example.com/pasted">pasted link</a> in it.</p>
<ul><li>PASTE item one</li><li>PASTE item two</li></ul>
<p><span style="color:#c00000">PASTE red words</span> and <span style="background:#ffff00">PASTE marked words</span>.
</p>
"""
PASTE_CODE = "def paste_one():\n    return 'PASTE two'\n# PASTE three\n"


def edit(*do: str, what: str = "", **more) -> dict:
    """One run of a step: what the person does in the Doc, and what follows the first `sync` on the tool layer."""
    return {"what": what, "do": list(do), **more}


# Each step: `kind`; `api`, the Docs API edit of the same case its result is compared with, or None; `case`;
# `set`, `first` for the first ten minutes or `rest`; `layer`, the layer a run uses unless `--layer` says another;
# `footer`, the Doc is created with md2gdoc's footer (tool layer); `own_doc`, a raw-layer run gets a Doc of its
# own; `runs`. A run may hold `then`, the stages after the first `sync`, and `typing`, a `sync` made while the
# person types.
STEPS = {
    "H1": {"kind": "autocorrect", "api": None, "case": "CB-001", "set": "first", "runs": [edit(
        "Click at the very end of the line `Para after the block.` and press Enter.",
        "Type exactly, with the straight quotes of the keyboard, then one space: "
        "Wait... 1/2 (c) \"quoted\" 'single' a -- b",
        "Change nothing else, and do not undo what the editor changes by itself.")]},
    "H2": {"kind": "Shift+Enter", "api": "D12", "case": "CB-001", "set": "first", "runs": [edit(
        "In the code, click right after the word `alpha`, before the space.",
        "Hold Shift and press Enter once.")]},
    "H3": {"kind": "a paste of several lines", "api": None, "case": "CB-001", "set": "first", "runs": [edit(
        "In a plain text editor, type three lines: `PASTE one`, `PASTE two`, `PASTE three`. Select the three and "
        "copy them.",
        "In the Doc, click at the very end of the code line `gamma = 3` and press Enter.",
        "Paste with Cmd+V (Ctrl+V), not with `Paste without formatting`.")]},
    "H4": {"kind": "toolbar bold", "api": "D10", "case": "CB-001", "set": "first", "runs": [edit(
        "In the code, double-click the word `alpha` so that it alone is selected.",
        "Click the B button in the toolbar once.")]},
    "H5": {"kind": "the Code block building block", "api": None, "case": "CB-001", "set": "first", "runs": [edit(
        "Click at the very end of the line `Para after the block.` and press Enter.",
        "Open the menu Insert, then Building blocks, then Code block, and pick Python. If the menu has no Code "
        "block, this account's edition lacks it: press Ctrl-C here, nothing is stored, and say so in the README.",
        "Inside the new block type: hand = 1")]},
    "H6": {"kind": "Enter at the end of a block's last line", "api": "D16", "case": "CB-001", "set": "first",
           "runs": [edit("Click at the very end of the code line `gamma = 3`.",
                         "Press Enter once and type: LASTADDED")]},
    "H7": {"kind": "a suggestion", "api": None, "case": "CB-001", "set": "first", "own_doc": True, "runs": [edit(
        "At the top right, switch the mode from Editing to Suggesting.",
        "In the first paragraph, double-click the word `before` and type: SUGGESTED",
        "Leave the suggestion as it is, neither accepted nor rejected.")]},
    "H8": {"kind": "tick and untick a checkbox", "api": None, "case": "TL-001", "set": "first", "runs": [edit(
        "Click the checkbox of `Alpha task one`, so that it is ticked.",
        "Click the checkbox of `Beta task two`, so that it is open.")]},
    "H9": {"kind": "keys in a list", "api": None, "case": "LI-001", "set": "rest", "runs": [edit(
        "Click at the start of the text `Beta item two` and press Tab; click at the start of `Gamma item three` and "
        "press Tab twice, then Shift+Tab once.",
        "Click between `Alpha` and ` item one` and press Enter; click at the end of that item, press Enter and "
        "type: HANDITEM",
        "Click at the end of the last item, press Enter twice and type: AFTERLIST",
        "Click at the start of the text `HANDITEM` and press Backspace once.")]},
    "H10": {"kind": "markdown typed with `Automatically detect Markdown` on, then off", "api": None,
            "case": "PA-001", "set": "rest", "runs": [
        edit("In Tools, Preferences, switch `Automatically detect Markdown` on (remember how it was).",
             "At the end of the Doc press Enter and type each of these, Enter after each: **bold** then a space; "
             "# Heading; - item; 1. item; [] box; three backticks; ---", what="the setting on"),
        edit("In Tools, Preferences, switch `Automatically detect Markdown` off.",
             "At the end of the Doc press Enter and type each of these, Enter after each: **bold** then a space; "
             "# Heading; - item; 1. item; [] box; three backticks; ---",
             "Afterwards put the setting back as it was before run 1.", what="the setting off")]},
    "H11": {"kind": "a paste of rich text", "api": None, "case": "PA-001", "set": "rest", "paste": True, "runs": [
        edit("Open the file `paste.html` named above in a browser, select everything on the page and copy it; at "
             "the end of the Doc press Enter and paste with Cmd+V.",
             "Open the file `paste.py` named above in a code editor that colours code, select its three lines and "
             "copy them; press Enter and paste with Cmd+V.", what="pasted with Cmd+V"),
        edit("Copy the page `paste.html` as in run 1; at the end of the Doc press Enter and paste with `Paste "
             "without formatting` (Cmd+Shift+V).",
             "Copy the three lines of `paste.py` as in run 1; press Enter and paste the same way.",
             what="pasted without formatting")]},
    "H12": {"kind": "chips", "api": None, "case": "PA-001", "set": "rest", "runs": [edit(
        "At the end of the Doc press Enter, paste the address https://example.com/page and press Tab to accept "
        "the chip the editor offers.",
        "Press Enter and with @ insert a date chip (pick `Today`); with Insert, Dropdown, a dropdown of the "
        "editor's own preset `Project status`.",
        "Insert no person chip and no file chip: a real name must not reach the record.")]},
    "H13": {"kind": "the Insert menu: line, page break, table of contents, equation, footnote, header",
            "api": None, "case": "HD-001", "set": "rest", "own_doc": True, "runs": [edit(
        "At the end of the Doc press Enter, then Insert, Horizontal line; Insert, Break, Page break.",
        "Insert, Table of contents; Insert, Equation, and type x=1 in it.",
        "Click after the word `before` of the first paragraph, Insert, Footnote, and type: HANDNOTE",
        "Insert, Headers and footers, Header, and type: HANDHEADER. Insert, Page numbers.")]},
    "H14": {"kind": "a table by the menu and the keys", "api": None, "case": "TB-001", "set": "rest", "runs": [
        edit("At the end of the Doc press Enter, then Insert, Table, two by two; type a, b, c, d in its cells.",
             "With the caret in its last cell press Tab (a new row); in the first cell of the case's own table "
             "click at the end and press Enter.",
             "Select the two cells of the first row of the new table and merge them; delete the last row of the "
             "case's table from the menu.", what="cells and rows"),
        edit("Click in the case's own table and, from the menu, delete the whole table.",
             what="the case's table deleted")]},
    "H15": {"kind": "images and drawings", "api": None, "case": "IM-001", "set": "rest", "runs": [edit(
        "Make a small image with nothing of your own in it: a screenshot of an empty part of this terminal.",
        "At the end of the Doc press Enter; insert that image by upload, once more by drag from the desktop, once "
        "more by paste.",
        "Insert, Drawing, New, draw a line and save; Insert, Chart, Bar.",
        "Click the image the case came with and drag a corner so that it is half as wide.")]},
    "H16": {"kind": "the style menu, alignment, indent and spacing", "api": None, "case": "PA-001", "set": "rest",
            "runs": [edit(
                "Click in the first paragraph and pick Heading 2 in the style menu; in the last, Title; at the end "
                "of the Doc press Enter, type SUBTITLE and pick Subtitle.",
                "Click in the paragraph `Alpha line one` and centre it; then click Increase indent; then set its "
                "line spacing to Double.")]},
    "H17": {"kind": "the toolbar and keys beyond bold", "api": None, "case": "CB-001", "set": "rest", "runs": [
        edit("On the words of `Para before the block.`, one each, in this order: italic, underline, "
             "strikethrough, a red text colour. On the words of `Para after the block.`: a yellow highlight, the "
             "font Courier New, superscript.",
             "On the code: `alpha` italic, `beta` underline, `gamma` a red text colour. Then select the whole line "
             "`beta = 2` and pick Format, Clear formatting.", what="one line cleared"),
        edit("Select the whole code, from before `alpha` to after `3`, and pick Format, Clear formatting.",
             what="the whole code cleared")]},
    # One key a run, so that each stored difference is one edit's: the frozen step did five things in one Doc.
    "H18": {"kind": "keys in a code run", "api": None, "case": "CB-001", "set": "first", "runs": [
        edit("In the code, click between `alpha` and ` = 1` and press Enter.", what="Enter inside a line"),
        edit("Click at the start of the code line `beta = 2` and press Backspace once.",
             what="Backspace at the start of a line"),
        edit("Click at the start of the code line `gamma = 3` and press Tab.", what="Tab at the start of a line"),
        edit("Click right before the code's first character, the `a` of `alpha`, and type: FIRST. Click right after "
             "its last, the `3` of `gamma = 3`, and type: LAST", what="text typed at both ends"),
        edit("Select the whole code, from before `alpha` to after `3`, and press Delete.",
             what="the whole code deleted"),
        edit("Select from between `alpha` and ` = 1` to between `gamma` and ` = 3`, and press Delete.",
             what="from the middle of the first line to the middle of the last, deleted")]},
    "H19": {"kind": "the native code block's own menu", "api": None, "case": "CB-018", "set": "first", "runs": [
        edit("The fence in the list item came in as a code block of the editor's own. In the block's menu at its "
             "top, pick the language C.",
             "Click at the end of its first line and type: HANDTYPED", what="another language, and text typed"),
        # How the editor lets a person delete a whole block was not looked up when this was written.
        edit("Delete the code block as a whole, in the way the editor offers: a handle or a menu on the block with "
             "Delete where it shows one, else select from before `alpha` to after `3` and press Delete. This "
             "wording was not checked against the editor: say in `--note` which way you used.",
             what="the block deleted as a whole")]},
    "H20": {"kind": "move a block; undo after a sync", "api": None, "case": "CB-501", "set": "rest",
            "layer": "tool", "runs": [edit(
                "Select the second code block whole (gamma, delta), cut it, click right before the first block and "
                "paste.",
                "Click in the paragraph `Para after the block.` and press Alt+Shift+Up twice.",
                then=[{"stage": "the Doc changed, then `sync`", "do": [
                    "`sync` has run. Go back to the Doc and press Cmd+Z once."]}])]},
    "H21": {"kind": "Find and replace, Replace all", "api": None, "case": "CB-501", "set": "rest", "runs": [edit(
        "Open Edit, Find and replace; find alpha, replace with ALPHA, match case on; click Replace all.")]},
    "H22": {"kind": "comments and suggestions of each kind", "api": None, "case": "CB-001", "set": "rest",
            "layer": "tool", "runs": [edit(
                "Select the word `before` and add the comment: on prose. Select the word `beta` of the code and add "
                "the comment: on code.",
                "Switch to Suggesting mode. Change `Para` of the first paragraph to PARA and accept the "
                "suggestion; change `block` of the first paragraph to BLOCK and reject it; select the whole last "
                "paragraph, press Delete and leave that pending; click after `gamma` in the code, type SUGGESTED "
                "and leave that pending. Switch back to Editing.",
                then=[{"stage": "the file changed, then `sync`", "change": ("alpha = 1", "alpha = 1  # HANDFILE"),
                       "ask": "Look at the Doc. Which of the two comments are still on their words, and which "
                              "pending suggestions are still there? Answer in a line: "}])]},
    "H23": {"kind": "autocorrect at more places", "api": None, "case": "CB-001", "set": "rest", "runs": [edit(
        "At the end of the Doc press Enter and type, each on a line of its own: lower case starts this sentence. "
        "Then: example.com/page and a space. Then: 1/2 (c) -- \"q\" 'q'",
        "Click at the end of the code line `gamma = 3`, press Enter and type the same three there.")]},
    "H24": {"kind": "the footer by hand", "api": None, "case": "CB-001", "set": "rest", "layer": "tool",
            "footer": True, "runs": [
        edit("The Doc ends with md2gdoc's footer. Click at the end of the footer's last bullet, press Enter and "
             "type: FOURTH", what="a bullet added to the footer"),
        edit("In the footer, select its first line, the label, and delete it.", what="the footer's label deleted"),
        edit("Select the whole footer, from its rule to its last bullet, and delete it.",
             what="the whole footer deleted"),
        edit("In the footer's line that holds the time, change the first digit to another digit.",
             what="a digit of the footer's time changed")]},
    "H25": {"kind": "a second document tab", "api": None, "case": "PA-001", "set": "rest", "own_doc": True,
            "runs": [edit("Add a tab to the document (the plus in the left panel) and type in it: SECONDTAB text.")]},
    "H26": {"kind": "select all and delete; undo; restore a version", "api": None, "case": "CB-001", "set": "rest",
            "own_doc": True, "runs": [
        edit("Press Cmd+A and Delete. Then press Cmd+Z once.", what="everything deleted, then undone"),
        edit("Change the word `before` to CHANGED. Then File, Version history, See version history, and restore "
             "the oldest version.", what="the oldest version restored")]},
    "H27": {"kind": "a list changed by the menu", "api": None, "case": "LI-001", "set": "rest", "runs": [
        edit("Select the three items of the list and click the checklist button.", what="made a checklist"),
        edit("Select the three items of the list and click the numbered list button. Right-click the list, Restart "
             "numbering, and give 5 as the start number.", what="made a numbered list that starts at 5")]},
    "H28": {"kind": "links by Cmd+K", "api": None, "case": "LK-001", "set": "rest", "runs": [
        edit("Select the word `before`, press Cmd+K and give https://example.com/hand",
             "Click the link `alpha link`, pick Edit link and change its address to https://example.com/changed",
             what="a link added, a link's address changed"),
        edit("Click the link `alpha link` and pick Remove link.", what="the link removed")]},
    "H29": {"kind": "another person's edit while `sync` runs", "api": None, "case": "CB-001", "set": "rest",
            "layer": "tool", "runs": [edit(
                "Click at the end of the line `Para after the block.` and do nothing yet.",
                typing={"change": ("alpha = 1", "alpha = 1  # HANDFILE"), "type": "RACE "},
                then=[{"stage": "`sync` once more"}])]},
    "H30": {"kind": "characters by the keyboard and the picker", "api": None, "case": "PA-001", "set": "rest",
            "runs": [edit(
                "At the end of the first paragraph press Opt+Space (a no-break space) and type: NBSP",
                "Press Enter, insert the emoji `grinning face` from the picker (Insert, Emoji), then the character "
                "`black star` from Insert, Special characters.")]},
}
FIRST = tuple(k for k, v in STEPS.items() if v["set"] == "first")
REST = tuple(k for k in STEPS if k not in FIRST)
FIRST_TEN_MINUTES = ("H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8", "H18", "H19")


def own_sha256() -> str:
    return hashlib.sha256(Path(__file__).resolve().read_bytes()).hexdigest()


def layer_of(step: dict, asked: str | None) -> str:
    layer = asked or step.get("layer", "raw")
    if layer == "raw" and (step.get("layer") == "tool"):
        raise SystemExit("hand.py: this step runs md2gdoc's `sync`, so it is of the tool layer alone")
    return layer


def docs_needed(step: dict, layer: str) -> int:
    """Docs one run of the step creates: the tool layer's `init` creates one, a raw-layer run only where the step
    asks for a Doc of its own."""
    return 1 if layer == "tool" or step.get("own_doc") else 0


def budget() -> tuple[int, int, int]:
    """(Docs every run of every step needs on its own layer, one more for the reused hand Doc; Docs counted so far;
    the limit)."""
    need = 1 + sum(docs_needed(s, layer_of(s, None)) * len(s["runs"]) for s in STEPS.values())
    return need, rt.docs_counted()["created"], rt.DOCS_LIMIT


def say_budget() -> None:
    need, used, limit = budget()
    print(f"Docs: {used} of {limit} created so far for step 1b, {limit - used} left; every run of every step, on "
          f"its own layer, needs {need}.")


# ---- what a run is made on: a live Doc, or the record's own answers

class LiveBench:
    """A run on a real Doc, through the frozen recorder's own classes."""

    def __init__(self, case: dict, layer: str, step: dict):
        self.case, self.layer, self.step = case, layer, step
        self.live = rt.Live()
        self.events = rt.Events(self.live, "hand")
        self.run = None
        self.own_doc: str | None = None
        self.pool_doc: str | None = None
        self.part = "footer" if step.get("footer") else "plain"

    def open(self) -> dict:
        live, case = self.live, self.case
        if self.layer == "tool":
            self.run = rt.ToolRun(live, case, "hand", self.events)
            init = self.run.init(self.part)
            if init.get("init_failed"):
                raise SystemExit("hand.py: `init` failed for this case, so there is no Doc to edit")
            self.doc_id, self.masker = self.run.doc_id, self.run.masker(self.part)
            self.run.clock = rt.CLOCK["later"] if self.part == "footer" else None
            text = self.run.base[self.part]["export"]
            self.route = "files.create"
        elif self.step.get("own_doc"):
            self.own_doc = self.doc_id = live.create(FRESH_NAME, case["markdown"])["doc_id"]
            text, _ = live.settle(self.doc_id, "the import")
            self.masker = rt.Masker()
            self.masker.learn_doc(self.doc_id)
            self.route = "files.create"
        else:
            self.doc_id = self.pool_doc = live.pool_doc(rt.HAND_NAME)
            live.update(self.doc_id, rt.BETWEEN)
            between, _ = live.settle(self.doc_id, "the text between two runs", present=rt.BETWEEN.strip())
            live.update(self.doc_id, case["markdown"])
            text, _ = live.settle(self.doc_id, "the import", differs_from=between)
            self.masker = rt.Masker()
            self.masker.learn_doc(self.doc_id)
            self.route = "files.update"
        return self._state(text)

    def link(self) -> str:
        return f"https://docs.google.com/document/d/{self.doc_id}/edit"

    def _state(self, text: str) -> dict:
        return {"export": rt.T(self.masker.text(text)),
                "documents.get": rt.slim_doc(self.live.get_doc(self.doc_id), self.masker)}

    def read(self, what: str) -> dict:
        text, _ = self.live.settle(self.doc_id, what)
        return self._state(text)

    def change_file(self, old: str, new: str) -> None:
        text = self.run.md.read_bytes().decode("utf-8")
        if old not in text:
            raise SystemExit(f"hand.py: the file no longer holds {old!r}, so the step cannot change it")
        self.run.md.write_bytes(text.replace(old, new, 1).encode("utf-8"))

    def sync(self, what: str) -> dict:
        """`sync` on the run's file, and what the record keeps of it: the command, the file, the state file, the
        export once it settled, the Doc."""
        run, masker = self.run, self.masker
        proxy = rt.Proxy(self.live, masker, on=self.doc_id)
        out: dict = {"sync": run.command(["sync", rt.FILE_NAME], proxy)}
        out["file_after"], out["state_after"] = run.file(masker), rt.stored_state(run.md, masker)
        text, _ = self.live.settle(self.doc_id, what)
        out["export_after"] = rt.T(masker.text(text))
        out["documents.get_after_sync"] = rt.slim_doc(self.live.get_doc(self.doc_id), masker)
        read = rt.reads_settled(out["sync"]["traffic"], None, out["export_after"]["text"])
        if read is not None:
            out[rt.UNSETTLED] = read
        return out

    def close(self) -> None:
        if self.run is not None:
            self.run.close()
        if self.own_doc:
            self.live.trash(self.own_doc)
            self.own_doc = None
        # every Doc this process created and has not trashed: one whose id never reached the run, because a
        # signal came between the answer to `files.create` and the line that keeps the id, is among them. The
        # reused hand Doc is kept: it is the one Doc made to stay.
        for doc_id in [d for d in self.live.made if d != self.pool_doc]:
            self.live.trash(doc_id)
        self.live.transients.clear()

    def counts(self) -> dict:
        return {"calls": dict(self.live.calls), "tried_again": self.live.retries, "docs_created": self.live.created}


class DryBench:
    """A run with no network and no person: each answer is one the record already holds for the case. The Doc
    before is the case's import (or `init`), the Doc after an edit is the Doc after the first Docs API edit the
    record holds as applied, and a `sync` is the one recorded after that edit. Nothing here says what a hand edit
    does; it shows that every step's path, from its first line to the stored entry, runs."""

    def __init__(self, case: dict, layer: str, step: dict, rec: dict):
        self.case, self.layer, self.step = case, layer, step
        self.route = "files.create" if layer == "tool" or step.get("own_doc") else "files.update"
        if layer == "raw":
            seen = rec["raw"]["observed"]
            self.first = seen["import"]
            self.entry = next(e for e in seen["edits"].values() if "after" in e and "error" not in e)
            self.after = self.entry["after"]
        else:
            seen = rec["tool_footer"]["runs"][0]["observed"] if step.get("footer") else rec["tool"]["observed"]
            self.first = {"export": seen["init"]["export_after"], "documents.get": seen["init"]["documents.get"]}
            self.entry = next(e for e in seen["doc_edits"].values() if "sync" in e and "error" not in e)
            doc = self.entry["documents.get_after_edit"]
            self.after = {"export": self.entry["export_after_edit"], "documents.get": doc.get("documents.get", doc)}
        self.file = case["markdown"]

    def open(self) -> dict:
        return {"export": self.first["export"], "documents.get": self.first["documents.get"]}

    def link(self) -> str:
        return "(dry: no Doc)"

    def read(self, what: str) -> dict:
        return {"export": self.after["export"], "documents.get": self.after["documents.get"]}

    def change_file(self, old: str, new: str) -> None:
        if old not in self.file:
            raise SystemExit(f"hand.py: the file no longer holds {old!r}, so the step cannot change it")
        self.file = self.file.replace(old, new, 1)

    def sync(self, what: str) -> dict:
        e = self.entry
        out = {"sync": e["sync"], "file_after": e["file_after"], "state_after": e["state_after"],
               "export_after": e["export_after"], "documents.get_after_sync": e["documents.get"]}
        if rt.UNSETTLED in e:
            out[rt.UNSETTLED] = e[rt.UNSETTLED]
        return out

    def close(self) -> None:
        pass

    def counts(self) -> dict:
        return {"calls": {}, "tried_again": 0, "docs_created": 0}


# ---- nothing of the person's own reaches the record

_WORD = re.compile(r"[^\W\d_]{3,}")
_OWN = ("person", "personProperties")


def refused(entry: dict) -> list[str]:
    """Why an entry is not stored whatever the person says: it holds a person chip, or a chip of a link that is not
    an example.com address."""
    out: list[str] = []

    def walk(node, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in _OWN:
                    out.append(f"{path}/{key}: a person chip")
                if key == "richLinkProperties" and "example.com" not in json.dumps(value):
                    out.append(f"{path}/{key}: a chip of a link that is not an example.com address")
                walk(value, f"{path}/{key}")
        elif isinstance(node, list):
            for i, value in enumerate(node):
                walk(value, f"{path}[{i}]")

    walk(entry, "")
    return out + rt.leaks(entry)


def export_texts(entry: dict) -> list[str]:
    """The texts of an entry a person's words could be in: each export and each file after a `sync`, the note and
    the answers typed at the terminal. The JSON of a Doc is not among them: its keys are no words of the Doc's,
    and a chip in it is refused by `refused()`."""
    parts = [entry, entry.get("sync_while_typing") or {}, *entry.get("stages", [])]
    out = [entry.get("note", ""), entry["after"]["export"]["text"]]
    for part in parts:
        out += [part[key]["text"] for key in ("export_after", "file_after") if key in part]
        out += [part["doc_before_sync"]["export"]["text"]] if "doc_before_sync" in part else []
        out += [part["answer"]] if "answer" in part else []
    return out


def new_words(entry: dict, run: dict, case: dict) -> list[str]:
    """The words of the entry's exports, files, note and answers that are in neither the case's file, the export
    before, the step's instructions nor the pasted files. A real name would be one of these."""
    known = set()
    for text in ([case["markdown"], PASTE_HTML, PASTE_CODE, entry["before"]["export"]["text"]] + run["do"]
                 + [x for stage in run.get("then", []) for x in stage.get("do", [])]
                 + [run.get("typing", {}).get("type", ""), " ".join(run.get("typing", {}).get("change", ())),
                    *[" ".join(stage.get("change", ())) for stage in run.get("then", [])]]):
        known.update(w.lower() for w in _WORD.findall(text))
    seen = {w.lower() for text in export_texts(entry) for w in _WORD.findall(text)}
    return sorted(seen - known)


# ---- one run

def instructions(step_id: str, step: dict, n: int, run: dict, bench) -> None:
    print(f"\n{step_id} ({step['kind']}), run {n} of {len(step['runs'])}"
          + (f": {run['what']}" if run["what"] else "") + f", on {bench.case['id']}, the {bench.layer} layer\n\n"
          f"Open {bench.link()} and do exactly this:\n")
    for k, line in enumerate(run["do"], 1):
        print(textwrap.fill(f"{k}. {line}", 100, subsequent_indent="   "))


def make(step_id: str, n: int, layer: str, bench, rec: dict, note: str, ask, wait=time.sleep) -> dict | None:
    """One run of a step on a bench, from the Doc before to the entry; None where the Doc did not change."""
    step = STEPS[step_id]
    run = step["runs"][n - 1]
    before = bench.open()
    if step.get("paste"):
        folder = Path(tempfile.mkdtemp(prefix="md2gdoc-roundtrip-paste-"))
        (folder / "paste.html").write_text(PASTE_HTML, encoding="utf-8")
        (folder / "paste.py").write_text(PASTE_CODE, encoding="utf-8")
        print(f"\nWhat to paste is in two files: {folder / 'paste.html'} and {folder / 'paste.py'}")
    instructions(step_id, step, n, run, bench)
    typing = run.get("typing")
    raced = None
    if typing:
        ask(f"\nPress Enter here, then within {TYPING_HEAD_START} seconds start typing `{typing['type']}` there, "
            "again and again, until this terminal says STOP. ")
        bench.change_file(*typing["change"])
        wait(TYPING_HEAD_START)
        raced = bench.sync("the sync made while the person typed")
        ask("\a\nSTOP typing. Press Enter here when your hands are off the Doc. ")
    else:
        ask("\nPress Enter here when it is done (Ctrl-C stores nothing). ")
    after = bench.read("the hand edit")
    if rt.digest(rt.renumbered(before["documents.get"])) == rt.digest(rt.renumbered(after["documents.get"])) \
            and before["export"] == after["export"]:
        print("The Doc is as it was before: nothing is stored. Was the edit made in this Doc?")
        return None
    entry = rt.hand_entry(step_id, {"kind": step["kind"], "do": run["do"], "api": step.get("api")}, layer, before,
                          after, rec)
    entry["route"] = [bench.route, "hand edit"]
    entry.update({"run": n, "of_runs": len(step["runs"]), "what": run["what"], "note": note,
                  "hand_py_sha256": own_sha256(), "case": bench.case["id"]})
    again = sum(1 for e in rec["hand"]["edits"]
                if (e["step"], e.get("run", 1), e["layer"]) == (step_id, n, layer))
    if again:
        entry["again"] = again + 1
    if raced is not None:
        entry["sync_while_typing"] = {"file_changed": list(typing["change"]), "typed": typing["type"], **raced}
    elif layer == "tool":
        entry.update(bench.sync("sync"))
    stages = []
    for stage in run.get("then", []) if layer == "tool" else []:
        kept: dict = {"stage": stage["stage"]}
        if "do" in stage:
            print()
            for line in stage["do"]:
                print(textwrap.fill(line, 100))
            ask("\nPress Enter here when it is done. ")
            kept["do"] = stage["do"]
            kept["doc_before_sync"] = bench.read("the second hand edit")
        if "change" in stage:
            bench.change_file(*stage["change"])
            kept["file_changed"] = list(stage["change"])
        kept.update(bench.sync(stage["stage"]))
        if "ask" in stage:
            kept["asked"], kept["answer"] = stage["ask"], ask("\n" + stage["ask"])
        stages.append(kept)
    if stages:
        entry["stages"] = stages
    return entry


def checked(entry: dict, run: dict, case: dict, ask) -> bool:
    """Whether the entry may be stored: nothing that reads as a person, and every new word seen by the person."""
    found = refused(entry)
    if found:
        print("Nothing is stored: " + "; ".join(found[:5]))
        return False
    words = new_words(entry, run, case)
    if words:
        print(textwrap.fill("Words the entry holds that the step did not ask for: " + ", ".join(words), 100))
        if ask("Is every one of them free of a real name, address or file title? Type yes to store: ") != "yes":
            print("Nothing is stored.")
            return False
        entry["words_seen_by_the_person"] = words
    return True


def store_entry(rec: dict, entry: dict, command: str, started: str, seconds: int, counts: dict,
                count: bool = True) -> None:
    """The entry into the case's file and the run into the status file; `count` false leaves the status file's
    summary, which reads every case file, to the packing that follows."""
    rec["hand"]["edits"].append(entry)
    rec["hand"]["note"] = ("edits a person made in the Docs editor by tests/roundtrip/hand.py, each run once and "
                           "dated; no test runs them again")
    rt.save_record(rec)
    status = rt.load_status()
    status["runs"].append({"command": command, "recorder": rt.RECORDER, "cases": 1, "started": started,
                           "seconds": seconds, **counts, "hand": True, "hand_py_sha256": own_sha256()})
    rt.save_status(status, count)


def cmd_run(args) -> int:
    step = STEPS.get(args.step)
    if step is None:
        raise SystemExit(f"hand.py: no such step; the steps: {', '.join(STEPS)}")
    if not 1 <= args.run <= len(step["runs"]):
        raise SystemExit(f"hand.py: {args.step} has {len(step['runs'])} runs")
    case = cases_mod.BY_ID.get(args.case or step["case"])
    if case is None:
        raise SystemExit("hand.py: no such case")
    layer = layer_of(step, args.layer)
    rt.check_state()
    rec = rt.load_record(case["id"])
    if rec is None:
        raise SystemExit(f"hand.py: {case['id']} is not recorded; a hand edit is stored in a recorded case's file")
    say_budget()
    need, (_, used, limit) = docs_needed(step, layer), budget()
    if used + need + 1 > limit:
        raise SystemExit(f"hand.py: this run may create {need + 1} Docs and {limit - used} are left")
    rt.one_recorder()
    started, t0 = rt.now(), time.time()
    bench = LiveBench(case, layer, step)
    try:
        entry = make(args.step, args.run, layer, bench, rec, args.note, input)
    finally:
        bench.close()
    if entry is None:
        return 4
    if not checked(entry, step["runs"][args.run - 1], case, input):
        return 4
    command = f"hand.py run {args.step} --run {args.run} --case {case['id']} --layer {layer}"
    store_entry(rec, entry, command, started, round(time.time() - t0), bench.counts(), count=args.no_repack)
    print(f"stored under `hand` in {rt.record_path(case['id']).name}: text changed in "
          f"{len(entry['landed']['before'])} paragraphs, to {len(entry['landed']['after'])}; compared with "
          f"{entry['compared_with'] or 'no API edit'}; hand-only: {entry['hand_only']}")
    if not args.no_repack:
        rt.cmd_repack(None)
        import report
        text = (HERE / "README.md").read_text(encoding="utf-8")
        (HERE / "README.md").write_text(report.readme_with(text, report.generated(rt.load_status(),
                                                                                  report.records())),
                                        encoding="utf-8")
        print("the record is packed again and the README's block written again")
    say_budget()
    return 0


def cmd_dry(args) -> int:
    """Every run of the steps named, or of every step, from the record's own answers, stored in a temporary copy
    of the case's file. Prints one line a run. No call to Google and no change to the record: the work is done by
    a second process whose record folder is the temporary one, since the recorder fixes its paths as it loads."""
    import os
    import subprocess

    if not args.inside:
        say_budget()
        tmp = Path(tempfile.mkdtemp(prefix="md2gdoc-roundtrip-hand-dry-"))
        try:
            ids = {STEPS[k]["case"] for k in args.steps or STEPS}
            for name in [rt.store.SHARED_FILE, rt.STATUS_FILE.name] + [rt.record_path(i).name for i in ids]:
                shutil.copy(rt.RECORD_DIR / name, tmp / name)
            env = {**os.environ, "MD2GDOC_ROUNDTRIP_RECORD": str(tmp)}
            return subprocess.run([sys.executable, str(Path(__file__).resolve()), "dry", "--inside", *args.steps],
                                  env=env).returncode
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if rt.RECORD_DIR.resolve() == (HERE / "record").resolve() or rt.STATUS_FILE.parent != rt.RECORD_DIR:
        raise SystemExit("hand.py: a dry run writes to a temporary folder alone")
    done = 0
    stored_before = len([r for r in rt.load_status()["runs"] if r.get("hand")])  # a real entry may be there
    for step_id in args.steps or list(STEPS):
        step = STEPS[step_id]
        case, layer = cases_mod.BY_ID[step["case"]], layer_of(step, None)
        for n, run in enumerate(step["runs"], 1):
            rec = rt.load_record(case["id"])
            entry = make(step_id, n, layer, DryBench(case, layer, step, rec), rec, "a dry run",
                         lambda prompt: "dry: no person answered" if prompt.lstrip().startswith("Look") else "",
                         wait=lambda seconds: None)
            assert entry is not None, f"{step_id} run {n}: the dry Doc did not change"
            assert not refused(entry), refused(entry)
            assert checked(entry, run, case, lambda prompt: "yes")
            before = len(rec["hand"]["edits"])
            store_entry(rec, entry, f"hand.py dry {step_id} --run {n}", rt.now(), 0,
                        {"calls": {}, "tried_again": 0, "docs_created": 0}, count=False)
            back = rt.load_record(case["id"])["hand"]["edits"]
            assert len(back) == before + 1 and rt.digest(back[-1]) == rt.digest(entry), f"{step_id} run {n}"
            done += 1
            print(f"dry {step_id} run {n} of {len(step['runs'])} on {case['id']}, {layer}: stored and read "
                  f"back; stages {len(entry.get('stages', []))}; words to confirm "
                  f"{len(entry.get('words_seen_by_the_person', []))}", file=sys.stderr)
    assert len([r for r in rt.load_status()["runs"] if r.get("hand")]) == stored_before + done
    print(f"{done} runs of {len(args.steps or STEPS)} steps went from the first line to a stored entry, dry")
    return 0


def cmd_list(args) -> int:
    for step_id, step in STEPS.items():
        layer = layer_of(step, None)
        print(f"{step_id:4} {step['set']:5} {step['case']} {layer:4} runs {len(step['runs'])}, Docs a run "
              f"{docs_needed(step, layer)}: {step['kind']}")
        for n, run in enumerate(step["runs"], 1):
            if run["what"]:
                print(f"       run {n}: {run['what']}")
    print(f"\nThe first ten minutes: {', '.join(FIRST_TEN_MINUTES)}. Dropped:")
    for line in DROPPED:
        print(textwrap.fill(f"- {line}", 100, subsequent_indent="  "))
    say_budget()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="the steps, their runs and the Docs left").set_defaults(fn=cmd_list)
    p = sub.add_parser("run", help="one run of one step: says what to do, waits, stores what the Doc then holds")
    p.add_argument("step")
    p.add_argument("--run", type=int, default=1, help="which run of a step that has several (default 1)")
    p.add_argument("--case", help="another case than the step's own")
    p.add_argument("--layer", choices=("raw", "tool"), help="another layer than the step's own")
    p.add_argument("--note", default="", help="a line stored with the entry: what you saw that the Doc does not hold")
    p.add_argument("--no-repack", action="store_true", help="leave packing the record and the README's block to "
                                                            "later commands")
    p.add_argument("--calls", type=int, required=True, metavar="CAP",
                   help="the cap on the running total of calls to Google that record.py, hand.py and pilot.py share "
                        "and keep across runs (`rt.use_calls`, PT-080)")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("dry", help="every run with no network and no person, stored in a temporary folder")
    p.add_argument("steps", nargs="*")
    p.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(fn=cmd_dry)
    args = parser.parse_args(argv)

    def stop(signum, frame):  # SIGTERM or SIGHUP: an exception, so the run's `finally` trashes its Doc
        raise rt.Stop(f"signal {signal.Signals(signum).name}")

    if args.command == "run":
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, stop)
        rt.use_calls(args.calls)
    try:
        return args.fn(args)
    except rt.Stop as e:
        print(f"hand.py: stopped: {e}", file=sys.stderr)
        return rt.STOPPED
    except rt.Fatal as e:
        raise SystemExit(f"hand.py: {e}") from None


if __name__ == "__main__":
    sys.exit(main())
