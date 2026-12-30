---
status: accepted
date: 2026-12-07
---

# PD-005 - Each side is compared only with its own last text, and one reader of markdown carries a change across

Related: PG-01, PG-04, PG-03, PD-001, PD-002, PD-003, PD-004, PT-066, PT-064, PT-063, PT-062, PT-071

## Context and problem

Step 2 of the plan in [chadkit/work/PT-066.md](../work/PT-066.md): one design for the rebuild of
[md2gdoc.py](../../md2gdoc.py), from the round-trip record under
[tests/roundtrip/record/](../../tests/roundtrip/record/), which [its README](../../tests/roundtrip/README.md) says
how to read. A case is cited as `CB-009 tool F08`: the case, the layer (`raw` is Google alone, `tool` is md2gdoc as
run), the edit.

**Which is the product.** The design is two things, and each has one job:

- **The simulation under [tests/roundtrip/design/](../../tests/roundtrip/design/) is the reference for R3 to R5 and
  R7.** [carry.py](../../tests/roundtrip/design/carry.py) is the pairing, the carry, the check and the conflict;
  [reader.py](../../tests/roundtrip/design/reader.py) stands in for the one reader;
  [judge.py](../../tests/roundtrip/design/judge.py) is a second look by another library that shares no code with
  them; [plants.py](../../tests/roundtrip/design/plants.py) are the faults that prove the judge;
  [stage1.py](../../tests/roundtrip/design/stage1.py) is R1, R2 and R8 over the recorded commands.
  `uv run` on [sim.py](../../tests/roundtrip/design/sim.py) runs it all in a few minutes and writes
  [results.txt](../../tests/roundtrip/design/results.txt); its part 6 puts the exports of the
  [write-side pilot](../../tests/roundtrip/pilot/README.md), which are real, through the same carry. The builder
  ports it into the one file with the tool's own reader and must reproduce that file's numbers.
- **This record states the rules, the reasons and the decisions**, and points at the code for the how. Where the
  two differ, the code is right about R3 to R5 and R7 and this record is wrong.

What the record shows of md2gdoc today reduces to four causes:

1. **It acts on one read of the export.** 115 reads of an export were not the one the Doc settled on (CB-001
   tool_footer D05, read 3 of 6; CB-017 tool F02 holds two in one run).
2. **The Doc's form is computed with the file as an argument**, so a file edit that breaks a fence makes the
   unchanged Doc read as changed: 62 of the 64 conflicts after an edit of the file alone (CB-001 tool F22).
3. **The state file holds what md2gdoc computed, and the next run computes it again.** 208 of 5,174 second syncs
   are not quiet: 79 after an exit 2, 129 after an exit 0, and 104 replace the whole Doc after a Doc edit (CB-007
   tool D01).
4. **Lines are read by pattern, wherever they stand, by six functions that disagree** (EN-002, TB-002 tool `init`;
   CB-510, FT-003, FT-564 tool `sync_again`; CB-511 tool).

One fact changes what is possible: Google alone keeps a fence. Sent as written through `files.update`, a fenced or
indented block is a code block in the Doc and a fence in the export, its lines byte for byte (CB-001, CB-007,
CB-018 raw). The code run of PD-001 is no longer needed.

## Considered options

The option taken is last in each list.

1. **Reading the Doc.** One read (cause 1). A wait after each write (the one-off reads are no lag). **Two reads
   that agree, each held against the `documents.get` read between them** (R1).
2. **What is compared.** Normalize both sides until they agree (causes 2 and 4). A model of Google's converter (a
   second converter to keep true). **Each side against its own last text, and nothing predicted** (R2).
3. **Pairing the file's units with the Doc's.** By equal readings: Google rewrites style, target and kind on its
   own (LK-573, HT-002, LK-004 raw), so every such unit was a conflict. **By words alone; whether a style, a target
   or a kind changed is asked of the old export against the new, never of the file against the Doc** (R4).
4. **Writing a changed unit into the file.** From the Doc's reading: it writes `http://docs/a.md` over the file's
   relative target. **From the file's own reading with the Doc's difference applied to it, then read again and
   checked** (R5).
5. **A change that cannot be carried.** Refuse the whole sync, as the last draft did: an image pasted in the Doc
   then blocks every pull and push for good. **Stop the units it touches, carry the rest, and write the stopped
   ones as a conflict** (R5).
6. **Writing the Doc.** The whole replace where the edit path cannot write. **Inside the element the Doc holds;
   where no request makes the real thing, a way without a whole replace is the default** (R6, PLR-20261207-02),
   **each way taken from a measurement of the pilot or of the record.**
7. **Merge.** A new merge on units. **`merge3()` and `put_back()` as they are, on the file's own lines** (R7).
   **Departure, 2026-12-08:** the build does not keep this option for rules 2. It merges a state of rules 2 by a new
   `merge_b`, decided by the main session and reported to the maintainer; `merge3()` and `put_back()` stay unchanged
   for rules 1. It is not the rejected merge on units: it still merges the base's lines, and units only widen a
   conflict or refuse a join (R7).

## Decision

### The measured properties, which step 3 must keep

Every applied Doc edit of the raw layer whose export changed, carried into the case's file (results file, part
1). The run fails when either row differs from the computed one.

| | carried | unchanged | conflict | stopped by rule | wrong | all |
| --- | --- | --- | --- | --- | --- | --- |
| All edits | 2,230 | 54 | 39 | 145 | 0 | 2,468 |
| Ordinary edits: word changed, line or paragraph added or deleted, split, join (D01-D09, D16-D20) | 1,505 | 4 | 26 | 15 | 0 | 1,550 |

- **Wrong is 0 under a judge that is itself proven.** The judge reads with mistune and asks, in order, whether the
  file's list of changes is the Doc's: on words and block marks; then word by word on what the change did to the
  word's styles, to its target, and to the kind of its block (quote depth, list type and depth, heading level,
  info string); then on file-only parts, bytes and spaces. It reads the file's side as it is: bold written into a
  heading is bold the file gained, which is how the two wrong carries of the last round are now caught (HD-001,
  HD-515 raw D28, fixed in the reader).
- **The pilot's real exports** (part 6), which no export put together by lines can stand for. On row 7's chains
  of edits on one unit the carry of step 2 was judged wrong in 3 of 35
  ([pilot README](../../tests/roundtrip/pilot/README.md), row 7): a unit split inside a word (HD-001, LI-001,
  TL-001) was cut at the word's end, and its own check passed it, because the check asked the carry what to expect.
  Two rules came of it: a split is cut after as many characters as the Doc's first half holds; and the check asks
  the Doc's export, not the carry, for the words of a changed unit. Now 38 of 38 are clean; met together in one
  sync, 36 are clean and 2 are a conflict, a table cell with two changes (TB-001), which a person will resent and
  step 3 looks at. Every other write of the pilot, read as an edit made in the Doc: 80 carries, 75 clean, 4 stopped
  by the footnote and image rules, 1 a conflict (a paragraph with a footnote moved and hard-broken onto the next).
  They brought four more rules into R3 and R5, the escape of a line that would open a block among them (pilot 11).
- **49 planted faults**, each run over all 2,468 edits and the 132 carries of part 6: every edit a plant changes is
  stopped by the check or judged wrong. None passes both, but for the allowances the table names, each a file with the
  same reading, and for the blind spot of the next point; a plant that changes nothing fails the run. Some plants bite
  only on made-up edits or on the pilot's: a word that needs an escape, a unit moved, the split inside a word, the
  tool's literal read as words. **The judge is also run alone**, on each plant's first way of writing with the check
  left out, since the check now stops faults only the judge used to catch: it judges 9,353 such files wrong and lets
  67 pass, by plant in the results file, which is how much of the proof rests on the check and not on the judge. On
  the pilot's task lists the judge let two plants pass, a change of kind swallowed and two boxes swapped, so it now
  holds each task line's state against the Doc's line with the same words; a split that left a space at its cut passed
  both, so it holds a written line's end. It called wrong a right carry, a box ticked as the text `[x] ` went, since
  it read the tick as the letter `x` (part 6); a tick is now a letter no text holds. One fault is not planted: an
  added unit that loses its styles, since no added unit of the record has any.
- **A unit the Doc did not touch keeps its bytes**, and the judge holds it: a line changed in form alone, a
  marker, a number, an underline, an info string, is wrong unless the Doc made a change of form to answer for it.
  **It has a blind spot**: such a fault made after the check is not seen where the same run of lines holds a
  changed word, or where the Doc's own change is one of form. Three plants show it: bullet markers rewritten
  pass on 97 of 476 edits, numbers reset on 17 of 99, an underline made a `#` on 3 of 24. Planted before
  the check, the carry's own check stops most of them, and a few still pass both on units the carry itself wrote
  (LI-545 D01, LI-020 D03, HD-002 D01); after the check stands `restore()` alone, which the port must keep as
  small. Step 3 closes the blind spot or keeps it named.
- **Conflicts on ordinary edits: 26 of 1,550, 1.7%.** Each cause is in the results file with three cases. Three
  of them are a heading joined with the paragraph after it, which the export shows as units deleted and added.
- **Stopped by rule, 145**: the Doc's body emptied, 75; a footnote made in the Doc, 22; an image added, 22; an
  HTML block changed otherwise than in words on one line, 14; front matter as the Doc shows it, 12.
- **Unchanged, 54**: the export's change is no change of reading: a page or section break, a break inside a
  heading or a table cell, which Google's export drops before the tool sees them. Two of the 54 are a real
  change the export hides: a paragraph joined with the quote after it still exports as two blocks (D20 on
  AL-001 and BQ-001), so the file does not follow and the tool cannot know.
- **Two edits together** (part 3; the second export is put together by lines, so it never splits a word: the
  real chains are the pilot's, above). As two syncs, the file and the snapshot being what the first left: 5,842
  of 5,842 second syncs clean. As two changes in one sync: 2,921 pairs,
  2,868 clean, 52 conflicts, 1 stopped by rule, none wrong. The conflicts are the price of a rule added after
  the last review found an info string overwritten there: units deleted and units added side by side stop
  their stretch, since which became which is not sure (48 of the 52; of the others, three fail the check and one
  stops on the footnote rule). That stop and the one counted as stopped by rule misfire: the Doc made no footnote
  and no image there, an added unit already held it (D09 with D20 on FN-001 and IM-001). In 2,859 the
  file is byte for byte the file two syncs give; the other clean ones differ in form where an item or a heading
  is split beside another change: an empty line between the halves, a setext underline kept on the second
  half. In three the `-` of a resolved box stays on one half only (TL-513 raw D06 with D02, D04 and D08), where two
  syncs keep it on both: a file-only part lost, which the judge does not see and step 3 must close.
- **Both sides changed** (part 4), the Doc's edit carried onto the file as it was, then `merge3()`: F61 10 of 10
  merged; F62 10 of 10 a conflict with both versions; F63 and F66 10 of 10 merged; F64 6 conflicts, the other 4
  Doc edits refused by Google; F65 9 merged and 1 conflict (LK-001: Google dropped the link on the new word).
- Of 76 changed units wrapped over lines, 73 kept their wrap.

Step 3 holds the tool's carry to the simulation's outcomes by a stored table, the simulation itself still on
markdown-it-py ([tests/test_release_b.py](../../tests/test_release_b.py)): wrong stays 0, no plant passes beyond what
is named above, ordinary conflicts stay at or under 2%, the list of rules that stop does not grow.

### R1 - A settled read

A command reads `files.export`, then `documents.get`, then `files.export` again, the two exports at least `read_gap`
seconds apart: the order the pilot read in. With the `documents.get` first, as this record had it, an edit landing
between it and the exports is in both exports, is stored in the snapshot under a revision id R2 then trusts, and never
reaches the file; with it between them, such an edit makes the two exports differ or the revision id stale. It costs
no call. Release A as built reads in this order. The read is *settled* when
the two exports agree byte for byte and pass two counts against that `documents.get`: a run in Roboto Mono outside a
code block needs an unescaped backtick outside the export's fences; and the export holds no fewer fenced blocks than
`documents.get` holds code blocks, a pair of U+E907 each. Else all three are read again: five tries at most, so up to
five `documents.get` and ten exports. When no try settles and all ten exports agree byte for byte, they are taken as
the Doc's with a warning; otherwise exit 1, nothing written. Measured: every stored pair accepted, all 115 one-off
reads rejected.

**Proposed change, not built.** Ten agreeing exports with no code in them are taken as release A builds this rule,
and the file then loses its fence at exit 0 with a warning (found by the breaker of release A,
[tests/test_release_a.py](../../tests/test_release_a.py), `OnCB001`). The rule a design
should have: a read that failed the two counts is never taken where taking it would remove code from the file
that the Doc's own structure, the `documents.get` of that try, still shows; that is exit 1, nothing written.

A push by edits carries the `requiredRevisionId` of that `documents.get`. A stale one is refused with HTTP 400 and
nothing of the batch is in the Doc (pilot row 8, both cases, both runs). **The retry rule**, not built in release A,
which exits 3 at the first refusal: the command then begins again from the settled read, so the other writer's
change is carried or merged before anything is planned again, three times at most, then exit 3 with nothing of the
push written. A later batch of one push, a footnote's
text, carries the revision id the batch before it returned. Built for rules 2, 2026-12-08: `cmd_sync` begins a sync
again at most `RETRIES`, 3, times when Google refuses its batch with the stale revision's own message
(`stale_revision`), then exits 3, `refused_doc_changed`; `push` on rules 2 does not begin again and exits 3 at the
first such refusal. Release A, which a state of rules 1 runs, still exits 3 at the first refusal. The writer sends no
footnote, so a push is one batch. `files.update` has no such guard: before a whole
replace one more export is read and must equal the settled read, else exit 3.

### R2 - Each side is compared only with its own last text

The state file holds two texts and nothing computed: `local`, the file's body as the command read or wrote it, and
`snapshot`, the Doc's body as a settled read gave it. The rules number becomes 2. The file is to be read and written
byte for byte; `read_md()` reads it with universal newlines today, so a lone CR and mixed line ends are not kept, a
known difference the writer's part closes.
**Amended 2026-12-15 (PT-066):** closed: `write_md()` gives every line its own line end back (`own_lines()`).

- The file changed if and only if its body differs from `local`; the Doc if and only if its settled read differs
  from `snapshot`. The two sides are never compared with each other.
- **The state moves only over what the command can account for.** A `batchUpdate`'s reply holds the revision it
  made. When the `documents.get` of the settled read after the write holds that revision, nobody wrote between and
  the read is stored: it did after all 234 plain batches of the pilot, and after its 24 waits the id had not
  moved; with an edit put between the write and the read it was another id, and that read held a unit the command
  did not write (pilot row 8). Then the state stays, the command says so, and the next sync merges: the file's
  change meets its own writing coming back, which R7's same-reading rule passes (built 2026-12-08,
  `same_reading_kept`; part 1 of release B made it a conflict). No byte of another unit is held
  against the read before: a written list item changes the two spaces that end its neighbour (pilot row 6). Not
  measured: a person as the other writer (hole W7). As measured 2026-12-09, the live run's W7 on two Docs each, an
  API edit standing for the person ([tests/roundtrip/live/README.md](../../tests/roundtrip/live/README.md)): sent
  between md2gdoc's settled read and its batch, Google refused the batch and the sync ended at exit 0 with the Doc
  reading as the file; sent right after the batch, md2gdoc said the Doc changed again and kept the state, and the next
  sync pulled the edit. A person's own hand is still not measured.
- Before a command writes the file it reads it again; other bytes than at its start are exit 3 (as built in part 1
  of release B the texts are compared decoded, so a change of line ends alone passes; R2's known difference).

Measured: of 5,095 second syncs that read an export, 5,085 read the settled export after the first sync byte for
byte; in the other 10 the scenario writes the Doc between the two.

### R3 - One reader

One function reads markdown, for the file and for the export. It gives a flat list of *units*, each a leaf block,
with its **kind** (type, level or list type, box, quote depth, list depth), its **tokens** (a word, one other
character, a space or a break, each with styles and target; in code a token is a line), its **lines** as written,
and its **file-only parts**: a comment, a tag, a link title, a definition line, an info string, the `-` of a
resolved box, front matter.

Four readings are rules: `- [-]` is a box in the state *resolved*, which Google shows open; **bold in a heading is
never in the reading**, since Google shows every heading in bold; the tags `<b>`, `<i>`, `<s>`, `<code>` and their
long names read as styles; an HTML block's reading is its text without tags. An item with no text is a unit. A box
whose item opens with `\[x\]` or `\[-\]` is read as it stands; whose words those are is R6's rule. A fence closes only
on a fence line of its own character at least as long: code holding shorter fence lines is one unit, which Google
exports under a longer fence (CB-015, CB-104, CB-275, CB-399 raw) and no recorded edit of it is carried wrong
(CB-015). 0.1.0's `_fold_code_runs()`, which the build review found misreads it, stays on the frozen paths.

**The reader need not be right, only the same on every text.** A construct it misreads is a unit whose file words
and Doc words differ, and R4 and R5 then pair it loosely or stop. The stand-in is markdown-it-py; all but 70 of
the 13,518 units of the 551 imports pair by the same words. The tool's reader follows CommonMark for blocks,
tables and emphasis, written in the one file (PD-002); there is no simpler rule for emphasis and no unit left
unread.

### R4 - Pairing, and the Doc's change

Every comparison of lists is `difflib.SequenceMatcher` with `autojunk` off, from the standard library.

- **Pairing is only for placing a change, so it compares words alone**: the same words in order; then units whose
  tokens have a `ratio()` of 0.6 or more; then a unit whose words are there once on each side, wherever it stands.
- **The Doc's change is measured between its two exports only**, as steps on units: *changed*, *deleted*, *added*,
  *split*, *joined*, *moved*. One old unit against one new is a change whatever its words; code blocks side by
  side, as many new as old, are each a change, so a rewritten block keeps the file's fence.
- **A stretch** is the steps on units that stand side by side in the Doc with no unchanged unit between them.
  Which old unit became which new one is sure only from stretch to stretch, so a stretch is carried or stopped
  as one.

### R5 - A change is carried into the file's own lines, the file is read again, and a stop is a conflict on its units

**Amended 2026-12-12 (PT-066 plan step 4.2):** where only the gdoc changed since the last sync, a stretch the check
stops is written from the gdoc's reading, in the md's own form where it can be (a link's title, a table's delimiter row,
a fence left open closed first), when every md unit in it reads as its gdoc unit (a relative link target included, since
the reading holds it), no file-only part is lost (a comment, a link title, an entity, a reference link, a table's
alignment column by column) and the result reads again unit for unit; else every stopped stretch stays a conflict. Never
where one of this rule's four rules names a stop, nor where the gdoc changed a table holding a cell past its last column
or sharing its header with one. A numbered item takes the gdoc's number where the md's number equalled the gdoc's
before, and only where the md did not change. Where both sides changed, a stop is a conflict as before (`_carry_read`,
`_by_reading`, `_renumbered` in [md2gdoc.py](../../md2gdoc.py)). Why: Chad answered G8, G9 and G14 `fix` in
[tests/test-misses.md](../../tests/test-misses.md) and marked CB-023 "no conflict when only the gdoc changed" (PT-066).
Given up: the stretch's md form where the reading differs; LK-003-D10 (bold inside a link) is written as three adjacent
links to one target.

For each step, on the file unit paired with the Doc's, as [carry.py](../../tests/roundtrip/design/carry.py) does it:

- **Changed.** The two exports' tokens are diffed and each difference is applied to the file unit's own tokens:
  new words take the style and target the file has there, and only a style or target the Doc changed is changed.
  So a relative target is never carried back (LK-573 raw D01). The lines are written the first of three ways
  that passes the check: the changed tokens alone; with the marks around them; the unit's text whole.
- **A box whose state the Doc changed takes the Doc's state**, `[-]` included, and the tool's literal
  form is read as the state it stands for (R6). **Code** goes line by line with the
  file's indent. **Deleted, split, joined, moved** units are the file's own lines cut, joined or moved, so what
  only the file holds goes along; a split is cut after as many characters as the Doc's first half holds, inside a
  word where the Doc cut there. **Added** units are written from their reading, after the file unit paired with
  the nearest paired Doc unit before them. A line that would open a block is written behind a backslash, as the
  export writes it; a unit that becomes another type of block has an empty line on each side.
- **Bytes.** A line the carry did not write keeps its bytes; a written line takes the file's usual line end.
- **The check.** The carried file is read again and must be, unit for unit, what the file was with exactly those
  steps, with no file-only part lost but with a unit whose words are gone from the Doc. A unit that had the words
  of the Doc's old unit must have the words of the Doc's new one: that is asked of the export, never of the carry.

**A stop never blocks the rest.** A step that cannot be carried, by the check or by a rule, stops its stretch;
every other stretch is carried and written. The stopped stretch is written into the file as one conflict between
the merge's markers, exit 2, with `pending` as PD-004 has it. A stretch that fails alone can pass inside a
longer one, where the Doc's change reads as other steps (8 of the 508 pairs below, none judged wrong). As
built 2026-12-08: the blocks go around the merge of the file's change with the carried stretches; one that cuts
a unit or fails `_write_fault` is taken to whole units, then up to three more on each side, at last the whole
file one conflict (R7). The sides:

- **Above `=======`**: the file's own lines of the units paired with the stretch, first to last.
- **Below**: the Doc's new units written from their reading, so with no escape and no heading bold of Google's,
  and with the file's own target wherever the Doc did not change it; a code block, a table row and a unit holding
  an image are the export's lines. Nothing where the Doc deleted the units.
- **Where no file unit is paired**: after the file unit paired with the nearest paired Doc unit before the
  stretch, around the file's unpaired units that stand there.
- **What the person does next** is what he does with any conflict: keeps a side or writes the unit, removes the
  markers, syncs; the file's unit then goes to the Doc. `pull --force` carries as `pull` does and takes the Doc's
  side of a stretch that stops or that both sides changed; lines the Doc did not change keep the file's form.
- **A footnote's or an image's stop shows the Doc's side for reading only.** The export gives a new footnote as
  `[^1]` with an empty `[^1]:` line (PA-001 raw D41) and an image as `![][image1]` with a `data:` address line
  (PA-001 raw D40). The stop writes the Doc's side between the markers with the footnote mark escaped and without
  the address line, so kept as it stands either would go to the Doc as plain text. The person keeps the
  file's side, which takes the footnote or image out of the Doc at the next push, or writes it in the file in
  markdown (`[^1]` with its `[^1]: text` line, `![alt](address)`), which R6 then writes. The judge holds that no
  carried file gains a footnote mark or an image.

Four rules stop a stretch before any carry is tried: in a file with front matter, a step on anything that stands
before the first unit the file and the Doc share, which is the Doc's showing of the front matter and also a
paragraph typed above it, since the export gives that as a heading over the front matter's rule (FM-001 raw
D08); a unit that gains an image; a unit that gains an unescaped footnote mark (a `[^` a person types is escaped by
the export and
is text); in an HTML block anything but words on one line. **One stop is whole**: a body emptied of words is exit
3, nothing written, naming `pull --force` to take it and `--replace` to send the file (as built 2026-12-08,
`refused_doc_emptied`, naming `md2gdoc pull --force` and `md2gdoc sync --replace`).

Measured: the 109 stopped edits give 132 conflicts, each file outside its markers line for line the carried
file. Of 508 pairs of a stopped edit and a clean one in one sync, 171 stand apart and in all 171 the clean one is
carried; in 329 the two are one stretch and stop together, which the record's three-unit files make common and a
real file makes rare. An image kept in the Doc and out of the file is not possible: the two sides may not differ
quietly.

### R6 - A file change is written inside the Doc's element, by requests the pilot or the record measured

**Amended by PD-006, 2026-12-12:** an edit no request writes in place rewrites its block by requests, then the
literal form, then a refusal; the whole replace is no longer R6's last way
([PD-006](PD-006-smallest-block-replace.md)).

**Amended 2026-12-15 (PT-066):** "as written", here and in the take-over, has one exception: a file that ends in a
code block or an HTML block nothing closes is sent with the line that closes it above the footer (`closed()`); the file
does not get that line, and no edit is planned from it.

`init` and a run given `--replace` send the file as written. Every other push writes only the units the file changed
since `local`, placed in the Doc through the pairing of R4 and planned against the `documents.get` of R1. **The
general rule (PLR-20261207-02): wherever a change has a way to be written without a whole replace, that way is the
default and the whole replace is the option.** Three ways, in this order: **requests** where a measurement shows they
give the real thing; the **literal form** where no request does and the form is measured; the **whole replace** where
neither is ("Every whole replace", below). Each row names the measurement that shows its requests applied and what the
export then gave, never the request reference alone; **a change with none is a hole whose default is the next measured
way**. "pilot 3" is row 3 of [the pilot recording](../../tests/roundtrip/pilot/README.md).

| Change in the file | Written by | The export then, and where measured | Default; option |
| --- | --- | --- | --- |
| Words in a paragraph, heading, item or cell | `deleteContentRange` and `insertText` at one index, the smallest range | The words; a real tick on the item stays (PA-001, TB-001 raw D01; pilot 12) | requests. As built 2026-12-08: words added at the end of an item, a heading or a quote only in a shape of `SHAPES`, else the whole replace (`model`) |
| A style or a link put on words | `updateTextStyle` with its `fields` | `**`, `*`, `~~`, a link, a code span for Roboto Mono (PA-001 raw D10, D25 to D28) | requests |
| A style or a link taken off words | No measured way: every recorded style edit sets one (PA-001 raw D10, D25 to D29) | - | whole replace; hole W11 |
| A code block the Doc holds: a line's words, a line added, a line deleted | Text between the two marks U+E907; a new line by a newline at a line's end; a line deleted with its break when it is not the first. A block that loses its first line is written line by line, each line taking the next one's words, and its last line deleted | Inside the fence, a line at the last line's end too (CB-001 raw D01, D03, D14; CB-013 raw D05; pilot 3). The first line with the opening mark is refused (CB-001 raw D05) | requests. As built 2026-12-08: a block written line by line only in a shape of `SHAPES`, else the whole replace (`model`) |
| A unit deleted | `deleteContentRange` over its paragraphs with their breaks; a code block with both its marks. A code block followed directly by a heading or a code block: no measured delete | Gone; the empty paragraphs that stood beside it stay in the Doc and the export shows one empty line (PA-001, LI-001 raw D05; CB-001 raw D23; IM-001 raw D93; pilot 10). A footnote goes with its paragraph. Refused with HTTP 400 where a code block follows (CB-024, CB-391 raw D23; [the record's README](../../tests/roundtrip/README.md)); not tried where a heading shares the closing mark's paragraph (CB-351) | requests; whole replace for that code block, hole W2 |
| A new paragraph after a paragraph or a list item | `insertText` of two newlines and the text at the end of the paragraph before; one newline after a list item, then `updateParagraphStyle` to `NORMAL_TEXT` and `deleteParagraphBullets` | A block of its own (pilot 3, PA-001 and LI-001). One newline after a paragraph is a hard-broken line of it, which is how a hard break in a paragraph is written (PA-001 raw D03) | requests |
| A new paragraph, item or box after a heading, a code block, a table, a quote, a rule or an image; first in the Doc | No measured way: after a heading one newline joins the new paragraph to the paragraph after it and two leave an empty heading (pilot 3, HD-001); after the others nothing was written | - | whole replace; hole W2 |
| A new list item; a new open box | `insertText` of a newline and the text at the end of the item before, or the text and a newline at the start of the item after | An item of that list, in a task list an open box; a real tick beside it stays (LI-001 raw D03; pilot 3, pilot 12) | requests |
| A new heading after a paragraph or a heading; a paragraph made a heading; a heading's level | The paragraph as above, one newline after a heading, then `updateParagraphStyle` | `## **text**` (PA-001 raw D30; pilot 3, HD-001) | requests |
| A heading made a paragraph | `updateParagraphStyle` is measured, and the plain paragraph then joins a paragraph beside it by a hard break, no empty paragraph standing there (HD-001 raw D31; pilot 3) | - | whole replace; hole W2 |
| A paragraph made an item or a box; an item made a paragraph; a new or moved list that joins no list beside it | `createParagraphBullets` with `BULLET_DISC_CIRCLE_SQUARE`, or `BULLET_CHECKBOX` for a box; `deleteParagraphBullets` | `* text`, `- [ ] text`, `text` (PA-001 raw D34; pilot 14; TL-001 raw D35) | requests |
| One item of a bullet list made a box; an item nested or brought out; a new item at another depth than the item before it; a new numbered item or list | No measured way: `createParagraphBullets` over one item made boxes of the whole list (pilot 14), and no measurement changes an item's depth | - | whole replace; holes W3, W4 |
| A unit moved | Written again at the new place by this table's row for a new unit of its kind, and deleted at the old, one batch: so a code block, rule or quote takes the literal form, and by default a moved code block turns from a real block into escaped text; a code block whose delete row above has no measured way is the whole replace. A table the whole replace, an image `insertInlineImage`, a paragraph's footnote `createFootnote` and its text, a list each item | At the new place with its words (pilot 10, LI-001). The pilot wrote the moved paragraph after one newline and it came back hard-broken onto the next (PA-001, FN-001): the two newlines are pilot 3's, not tried in a move. A ticked item: "A task list, the whole outcome" | the new unit's; `new_block` for a code block, rule or quote |
| A box ticked | No request ticks a box (shown under "A task list, the whole outcome"). The literal form: `[x] ` by `insertText` at the item's start | `- [ ] \[x\] text`, the same at a second read (pilot 1) | literal; whole replace (`- [x] text`, pilot 6) |
| A box unticked | The tool's literal: its four characters deleted. A real tick: `deleteParagraphBullets` then `createParagraphBullets` with `BULLET_CHECKBOX` over the item's text, its newline left out, one batch. An item that shows both: both. A nested item: whole replace, hole W3 | `- [ ] text`, byte for byte the export before the tick (pilot 1); an open box at its place in 3 lists of 3, all flat, in two of them alone in a list id of its own, which the export does not show (pilot 12). Both on one item: not measured, hole W1 | requests; whole replace. As built 2026-12-08: the tool's literal deleted by requests; a real tick unticked is the whole replace (`model`) |
| `[ ]` made `[-]`; `[-]` made `[x]` or `[ ]` | The literal form, `[-] ` at the item's start; from a real tick, after the untick. Where the item shows the tool's literal already, its one letter is changed, or its four characters deleted for `[ ]`: never a second literal before the first | `- [ ] \[-\] text` (pilot 6); the letter changed is a change of words (pilot 12) | literal; whole replace, which shows an open box and no sign |
| A table: a cell's words; a row deleted | The cell as words above; `deleteTableRow` | The words; the row gone (TB-001 raw D01, D37) | requests. As built 2026-12-08: a row deleted is the whole replace (`W5`) |
| A table: a row, a column or a table added; a column deleted | `insertTableRow`, `insertTableColumn` and `insertTable` give empty cells (TB-001 raw D36, D38, D39); filling them in the same batch, and deleting a column, are not measured | - | whole replace; hole W5 |
| A new code block, rule or quote; a paragraph made a quote or a code block | No request makes one (the request list, read 2026-12-07). The literal form, after one newline behind a plain paragraph: its source lines as paragraphs, or the marks put in as words, never a mark U+E907. Elsewhere, after two newlines, or for a block W6 names, no measured literal | Escaped text, never the block, joined to the paragraph before by hard breaks: ``\`\`\`python``, `qq \= 1`, `\---`, `\> text` (pilot 9); plain lines joined by hard breaks, six in pilot 11 | literal; whole replace, hole W6, where no literal is measured. Not built 2026-12-08: the whole replace (`new_block`). Built 2026-12-12 after a plain paragraph of one line, as measured; elsewhere refused (PT-066 plan step 7) |
| A new footnote | `createFootnote`, then `insertText` at index 1 of the segment its reply's `footnoteId` names, a second batch | `[^1]` and `[^1]:  text`, numbered by its place; the first batch alone leaves `[^1]:` empty (pilot 4, pilot 10) | requests; whole replace. Not built 2026-12-08: the whole replace (`footnote`) |
| A footnote's words changed; a footnote deleted; a hard break in an item or a cell | No measured way: only a new footnote's text was written, a footnote went only with its whole paragraph (pilot 10), and a newline in an item is a new item (pilot 3) | - | whole replace; hole W8 |
| An image | An address that opens `https://`: `insertInlineImage`; Google downloads it, and the tool makes no call to decide whether it can. Its answer to an address it cannot download is not measured (hole W8); a refusal is taken as pilot 8's, nothing of the batch in the Doc, and the push becomes the whole replace, whose import writes such an image as its line of text (IM-003, IM-571 raw). Any other address: no measured way | `![][image1]` and a `data:` address line: the alt text is not written, the request having no field for it (pilot 5) | requests for `https://`; whole replace otherwise, which keeps the alt text. Not built 2026-12-08: every image the whole replace (`image`) |
| The footer | Changed: its words and link by the first two rows. Created on a Doc with none, and removed: no measured way. No item was made right after a paragraph with no empty paragraph between (PA-001 raw D34 and pilot 14 had one), and a range to the body's end must leave its last newline, measured for a code block alone (CB-030 raw D23) | As those rows | requests when changed; whole replace, hole W2, when created or removed |

**The batch**: one a push, and one more for each new footnote's text. Its requests run from the Doc's last place to
its first, so each index is the `documents.get`'s own, but a request on text an earlier one put in comes right after
it, before any request at an earlier place, reckoned with that text, and a change of words is a delete, then an insert
at its start, as in every batch of more than one request the pilot sent (pilot 6, 10, 12, 13; FN-001 of pilot 10:
`insertText` at `81`, `createFootnote` at `107` inside its text, the delete at `25`) and every D01 of the record. A
batch refused for another reason than a stale revision, an image's aside, is exit 3 naming the request; the state
stays.

**Styles of new words.** Inserted words may take the styles of the words they replace or of the character before
them, and its link (EM-001, ST-001, CS-003, LK-003 raw D01; EN-004, CB-114 raw D03; a link not taken in LK-001 raw
D01, FT-563 raw D09). So each style or link the file's words have is set by `updateTextStyle`, and where the character
before or the words replaced hold a style or link the new words must not have, the change is the whole replace (W11):
an insert after a plain space still took bold from the words it replaced (EM-001 raw D01). So is a tool's `[x] ` put
before a first word with a style or a link, which only a style taken off would keep from it.

**A new block and the empty paragraph.** An import puts one empty paragraph between two blocks, none beside a
heading, after a code block's closing mark (a heading there shares the mark's paragraph, CB-351) or between a tight
list's items, and one first in a Doc that opens with a code block or a table (every raw import where a block is one
paragraph, as HT-005's, HT-531's and CB-369's are not: CB-001, CB-341, TB-001, BQ-001, LI-008, CB-024, CB-411).
After a list item the writer puts none, where the import has one: the export is the same, the Doc is not (pilot 3).

**Amended by PD-006, 2026-12-12:** only `--replace`, `init`'s footer write, the take-over and a state of rules 1
remain whole replaces ([PD-006](PD-006-smallest-block-replace.md)).

**Every whole replace**: a run given `--replace`; take-over's one (R9); an option set to `replace`; a hole's default;
an image Google refuses; `write_doc()` of [md2gdoc.py](../../md2gdoc.py) on a `Fallback` or with the Docs API off, for
rules 1. As built for rules 2, 2026-12-08, `_replace_b` makes every whole replace and `WHOLE` lists every reason, the
one place they are listed: `replace`, `take_over`, `tick`, `new_block`, `footnote`, `image`, the holes `W2` to `W5`,
`W8` and `W11`, and four the record above did not name: `mapping` (the Doc's paragraphs do not read as its export's
units), `unproven` (a change the writer is not proven for, such as an insert of a character class no recorded insert
holds), `model` (a request shape no recorded case proves) and `held` (a change of what the Doc holds beyond the words
that no request writes); "As built" below. Each but the
first is announced with its reason before it is sent (under `auto --run` by its `auto.log` line, which today comes
after it) and under `edits_only` is exit 3, nothing written, take-over's aside (R9). Before each, R1's one more export
must equal the settled read, which `init`'s footer write skips today; each carries the comments over as `write_doc()`
does. With the Docs API off `read_doc()` warns and takes two agreeing exports as the settled read; on a state of rules
2 that is exit 1 naming the API.

**The literal form on its way back.** Nothing in the Doc tells the tool's literal from a person's own words (pilot 1),
so the Doc is not read alone. **`\[x\]` or `\[-\]` behind a box of the snapshot is the tool's literal only where
`local` holds a task line with the same words in that state, and no line with that text itself; anywhere else it is
words, and is carried as words.** A file that holds such text of its own keeps it as text (the attack's case, part 6).
Where it is the tool's, the box and the text are **two signs of one state, and the sign that changed since
the snapshot wins**: the text deleted unticks the file's box, or opens a `[-]`; the box ticked beside the text changes
nothing; a real tick unticked beside the text unticks the file's box. Whenever the two signs then disagree or both say
ticked, the tool takes its text out of the Doc in that sync, the one write R6 makes with no change in the file. Part 6
runs 14 such cases, 7 on the pilot's exports as they are and 7 with one word or one box changed by hand, each with the
outcome it must have, and the run fails on another; three rest on an export nobody has seen (hole W1): a real tick
beside the text, made and unticked, and a box ticked with the text deleted. The writer reckons an item's indexes
behind the tool's four characters where the item shows them.
**A literal block is not read back as its block.** Its export is escaped text. Made up from pilot 9's export with an
empty line before it, as two newlines would give (part 6), it pairs with nothing, so it is quiet under R2, an edit
beside it is carried, and an edit inside it or its deletion in the Doc is a conflict on that stretch, the file's block
above and the Doc's text below, which a person will resent; the shape one newline gives is not run (W6). A change of
that block in the file writes its stretch of paragraphs again. **The closing check.** A push writes what differs
between the file's units and `local`'s, a box's state as much as words: an item ticked in `local` and open in the file
is an untick even where its words changed too, since changed words leave a real tick standing (pilot 12). After every
write the settled read is read by the rule above and its reading must equal the file's on every written unit, kind,
state, words and styles, a literal tick read as the state it stands for, a literal block, written after one newline
behind a plain paragraph, as that paragraph's with the block's lines joined by hard breaks (pilot 9). Else exit 3, the
state stays, and the command names the unit. Built in `push_b`, 2026-12-08, more exact: every unit, written or
not, is compared, as its reading and what the Doc holds beyond it (`held`), since a batch can spoil a unit beside the
one it writes; a difference is exit 3, `check_failed`. Run on the model of a Doc only, never live. As measured
2026-12-09: run on Google in each step of the live run's product runs that sent requests, each step's verdict in
[tests/roundtrip/live/README.md](../../tests/roundtrip/live/README.md).

**Amended 2026-12-12, as built (PT-066 plan step 7): a literal block is read back as its block** where `local` holds
the plain paragraph and that block side by side and the Doc's paragraph reads as the paragraph with the block's lines
joined by hard breaks, its escapes taken off, matched in order, and `local` holds no unit with that text itself; a
person's own such text stays words, as for the tick (`_literal_at`). The carry, the writer's pairing and the closing
check all read it so, so a person's edit of the literal's words, in its characters, is carried into the md's block;
an edit that leaves no such block (its closing fence deleted), a style or a link on its words, or a character outside
`LITERAL_CHARS` is a conflict, and the next sync is quiet. Written only as pilot 9 and W6
measured it: one insert of a newline and the lines at the end of a plain paragraph of one line, no style or link at its
end, an empty paragraph or the body's end after it, the paragraph unchanged in the same sync, each line of characters a
measured export gave back (`LITERAL_CHARS`); anywhere else `new_block`, which PD-006's block layer refuses. A request
beside or inside a literal stays hole W6, refused, so once written the literal and its paragraph take no md edit but by
`--replace` until W6's measurement is built in. On the model only: the reading back and a person's edits of a literal
have not run on Google. *Measured 2026-12-14* (the second live run, E4 of
[tests/roundtrip/live/README.md](../../tests/roundtrip/live/README.md)): a word changed in a literal or its paragraph
and units put in and deleted beside it applied as the model says and read back. A person's edits, by requests and not
typed: a line added and the fence word changed read back, a blank line put in and the closing fence deleted do not; nor
do the marks `( ) , : ; ! ? ~ / " '` in a code line, `***` and `___`. *Built 2026-12-15:* a word
changed in a code line or in the literal's paragraph, and a plain paragraph put in before the paragraph or after the
block, or deleted there, are written (`_literal_words`, `_beside_literal`); any other md edit there stays refused.

**As built, 2026-12-08.** The writer is `plan_b`, `push_b` and `_replace_b` in [md2gdoc.py](../../md2gdoc.py), proven
offline on the model of a Doc in [tests/test_docmodel.py](../../tests/test_docmodel.py), whose `Proof` holds it to the
record's and the pilot's recorded Docs, and by [tests/test_writer.py](../../tests/test_writer.py); nothing of it has
run against Google. It writes a state of rules 2 alone, which no user reached while `TAKE_OVER` was off (R9; on since
2026-12-09, below). Where the
build made a rule more exact than the text above:

- **A request is sent only in a shape the record proves.** Each request is read as its shape: its kind, what it
  carries, the paragraph it acts on and what stands on each side of it (`request_shapes`). A batch holding a shape not
  in `SHAPES`, the shapes the model gives at least one recorded case of as Google did and none otherwise, is the
  whole replace (`model`). So a row the table calls requests can still be the whole replace for one shape of it; the
  test `Record` gives how often. **Proposed 2026-12-15, rejected 2026-12-17 after the fourth live run:** a looser
  rule, a request sent where a proven shape matches its kind, what it carries, the kind of paragraph it acts on and what
  its range covers, whatever its place in the paragraph and what stands on each side, exceptions aside; it stays in the
  code, off, behind `PROOF_RULE`. Its definition, its test and why it was rejected are in
  [PD-006](PD-006-smallest-block-replace.md), "The looser proof rule" and its amendment of 2026-12-17.
- **An insert's content is proven by class.** Only plain ASCII letters and digits, single spaces, a newline and the
  punctuation the record's inserts hold (`INSERT_PUNCTUATION`) are sent by `insertText`; any other class, a comma or
  a letter beyond ASCII among them, is a shape outside `SHAPES`, so the whole replace (`model`), until the live run
  measures it (`_insert_classes`). A change never begins or ends inside a character a joiner, a mark or a surrogate
  pair makes of several (`clusters`).
- **What the Doc holds beyond the reading is written and checked** (`held`): a code block's language as Google names
  it (`CODE_LANGUAGE`), a table's alignment, a list's bullet character, delimiter and start number, a blank line
  between items, an image's address, the front matter as Google reads it, white space the reading folds and white
  space at a unit's start or end. A change of one of these that no request writes is the whole replace (`held`).
- **Rows of the table not built as written**, each the announced whole replace today: an image (`image`: no request
  of the writer writes one); a new footnote (`footnote`); a table row deleted (`W5`); a new or moved code block, rule
  or quote (`new_block`: the literal form of a block was not built until 2026-12-12, when it was built after a
  plain paragraph, PT-066 plan step 7); an untick of a real tick (`model`: pilot 12 kept
  the item in its list once and made a list of its own twice), and of a nested item (`W3`); a new bullet list the
  file writes with `-` or `+` (`held`: `createParagraphBullets` gives `*`, pilot 14). Words added at the end
  of an item, a heading or a quote, and a code block rewritten line by line, go by requests only where their shape is
  in `SHAPES`, else the whole replace (`model`). Built as written: the tool's literal tick, `[x] ` or `[-] ` before the
  words, and its untick by deleting those four characters.

**As built 2026-12-09.** `TAKE_OVER` is on (R9), so the writer writes every state of rules 2, which `init` makes and
the take-over makes of one of rules 1. The live run,
[tests/roundtrip/live/README.md](../../tests/roundtrip/live/README.md), sent its batches to Google on Docs it then
trashed; its steps count as recorded cases for `SHAPES`, which
[tests/test_docmodel.py](../../tests/test_docmodel.py) holds equal to what the record and the live run prove. What the
build took from it, each named in a comment of [md2gdoc.py](../../md2gdoc.py):

- New paragraphs after a heading, a code block, a table, a quote, a rule or an image, and first in the Doc: one
  insert of their words, each with the empty paragraph the import puts after it, at the start of the next unit where
  that is a plain paragraph (`_new_before`, W2); any other next unit stays the whole replace (`W2`).
- A new numbered item after a numbered item of its list: the insert of its words, Google numbering it and the items
  after it (W4); a new numbered list or a numbered box stays the whole replace (`W4`).
- A style or a link taken off words: `updateTextStyle` with the style's field false, or the code font or the link
  cleared (`UNSTYLE_FIELDS`, W11).
- An untick of a real tick: R6's pair, as C5 measured it on the first, the middle and the last item of three and on a
  list of one, but for the middle item between two boxes, whose shapes are outside `SHAPES` (the whole replace).
  Since 2026-12-17 that middle item is written by the same pair, as K3 measured it
  ([PD-006](PD-006-smallest-block-replace.md), its amendment of that date).
- An insert's classes of character: the punctuation and symbols of the live run's inserts the model gives as Google
  did join `INSERT_PUNCTUATION` (D1), and `SHAPES` names the other classes a live insert held in its shape.
- The footer's link line written as the Doc's footer already holds it, so a write of a Doc with a footer is no longer
  a link taken off (M8 found every such write the whole replace, `W11`).

Still the whole replace, by `WHOLE`: `new_block`, `footnote`, `image`, `W3` (nesting, a nested untick, one item of a
bullet list made a box), `W5` (a table row or column added or deleted), `W8` (a hard break, a paragraph the Doc holds
as lines joined by a hard break), the rest of `W2`, and `mapping`, `unproven`, `model` and `held` as above.

**A task list, the whole outcome.** `init` sends the file as written, so a box ticked at `init` is a real tick; a
tick made in the file later is the literal form under the default, and the Doc then shows both kinds while the
file holds `[x]` for both. **No way found is both in place and a real tick**: text, strikethrough, a paragraph made
out of a ticked one and a bullet made again were tried, and a tick came only from `files.create`, `files.update`
or a person (pilot 1, 2, 12, 13, 14). Strikethrough exports as `- [ ] ~~text~~` and cannot stand for a tick: the
export also strikes a really ticked item that holds no strikethrough (pilot 2, pilot 12).

A *real tick* is the box Google Docs itself holds as ticked; the *literal* form is the text `[x] ` (or `[-] `) written
in front of the item's words, behind an open box.

| Change | `tick: literal` (default): the Doc shows | `tick: replace`: the Doc shows | The file after the next sync | Shown by |
| --- | --- | --- | --- | --- |
| Tick in the file | An open box and `[x] ` before the text | A real tick; the whole Doc written again | `[x]`, unchanged | pilot 1, 6 |
| Untick in the file | An open box: the text taken out, or a real tick unticked by requests | An open box; the whole Doc written again | `[ ]`, unchanged | pilot 1, 12; W9 |
| `[ ]` made `[-]` in the file | An open box and `[-] ` before the text | An open box, no sign | `[-]`, unchanged | pilot 6 |
| A ticked line moved in the file | At its new place an open box and `[x] `: a real tick becomes a literal one | A real tick at its new place | unchanged | pilot 6, 10 |
| A line added in the file | A new open box; `[x] ` before the text if the file ticks it | The box as the file has it | unchanged | pilot 3, 12 |
| Tick in the Doc | A real tick, made by the person; the tool's `[x] ` beside it is taken out by that sync | The same | `[x]` | hole W1 |
| Untick in the Doc | A real tick unticked, and the tool's `[x] ` beside it taken out. A literal one has an open box already: the person deletes `[x] ` | A real tick unticked | `[ ]` | hole W1 |
| `[x] ` typed into an open box's item in the Doc | Text, as typed: it ticks nothing | The same | `- [ ] \[x\] text` | part 6, made up from pilot 1 |

A tick or an untick made in the Doc comes back through the export either way (TL-001 raw, hand step H8), and R5
carries it.

**Amended by PD-006, 2026-12-12:** "until then the whole replace" below reads "until then a refusal"
([PD-006](PD-006-smallest-block-replace.md)).

**Read again 2026-12-12, W3:** one leading tab on one paragraph with no bullet when `createParagraphBullets` runs is
removed and the item put at level 0, not nested; a tab on an item that already has a bullet stays text (the live W3,
both runs; W3 in the list below). Several tabs, or several paragraphs at different depths, are not measured
([chadkit/work/PT-066.md](../work/PT-066.md), plan step 3).

**Holes of the write side.** The tool layer is recorded again once md2gdoc sends by these rules, and that recording
holds at least, each on two Docs:

| # | Not measured | The re-recording holds |
| --- | --- | --- |
| W1 | What a box exports as when a person ticks it: one made by `createParagraphBullets`, and one that shows the tool's `[x] `; an untick of an item with a real tick and that text. Not tried for a real tick by requests: a ticked item split in its middle, `replaceNamedRangeContent` | A hand step on each, the one short hand step asked of the maintainer; the two requests |
| W2 | Each change R6's table gives hole W2 | Each with the empty paragraphs the import has there written by the same batch, and the export read; until then the whole replace |
| W3 | An item nested or brought out; a new item at another depth than the item before it; an untick of a nested item; one item of a bullet list made a box. Candidate: `deleteParagraphBullets` then `createParagraphBullets` over the one item, the pair that unticks (pilot 12); pilot 14 sent the second alone | The pair tried; until then the whole replace |
| W4 | A new item in a numbered list, and the numbers after it | LI cases with numbers |
| W5 | A new row, column or table with its cells filled in one batch; a column deleted; a cell's style | TB-001 and a table of three columns; until then the whole replace |
| W6 | A literal block holding a blank line or a line that opens with a space or a tab; one written after two newlines or behind anything but a plain paragraph; the one-newline shape read back | Each, then a word changed in it, to decide whether it is read back as its block; until then the whole replace |
| W7 | A hand edit between the tool's read and its write, and after its write; `targetRevisionId` in place of `requiredRevisionId` | Row 8 again with a person as the other writer, and both ids |
| W8 | A footnote's words changed, a footnote deleted without its paragraph, a refused second batch that leaves one empty; an image's alt text and the literal form of an image line; `insertInlineImage` of an address Google cannot download; a hard break in an item or a cell | Each; until then the whole replace, and an empty footnote read back is R5's stop |
| W9 | The unticked item's own list id: what later edits and a numbered list make of it | Edits after an untick, and an ordered task list |
| W10 | A tick made in the file and a word changed in the same item in the Doc, one sync: R7 merges by lines, so it is a conflict a person will resent, and no rule here avoids it | F62 again on a task line; a merge by units is the rule it would take |
| W11 | A style taken off words, inserted or not: `updateTextStyle` with `bold`, `italic` or `strikethrough` false, the font and the link cleared | Each after an insert beside the style, on EM-001, CS-001, LK-001; until then the whole replace |

**As measured 2026-12-09**, by the live run, each measurement on two Docs whose runs agree byte for byte, the
recorder's own batches unless md2gdoc's sync is named; what Google gave, in
[tests/roundtrip/live/README.md](../../tests/roundtrip/live/README.md) under each item. The rule each answer changed is
under "As built 2026-12-09" above.

- **W1**: (d) an insert of a newline in a ticked item's middle left the first half ticked and the second an open box;
  (e) `replaceNamedRangeContent` over a ticked item's words changed them and kept the tick. Not measured: (a) to (c),
  a box ticked or unticked by a person's hand.
- **W2**: a new paragraph with the empty paragraph after it, inserted at the start of the next paragraph after a
  heading, a code block, a table, a quote, a rule and an image, and first in the Doc: applied, and md2gdoc reads each
  export as the file the edit gives. A heading made a paragraph with the empty paragraph after it: applied, not read
  as the file the edit gives. A code block deleted whose closing mark a heading shares: applied. One followed by a
  code block: refused, HTTP 400. The Doc's last paragraph deleted, its last newline left: applied. The footer written
  on a Doc with none by the writer's requests: applied; its removal was not sent, the writer finding no change to
  write and md2gdoc reading no footer in that export.
- **W3**: neither the pair nor leading tabs with `createParagraphBullets` changed an item's depth: the pair made the
  item a list of its own at the first level, the tabs stayed as text (on an item that had a bullet; read again
  2026-12-12 above, before the holes table). An item brought out: by the pair, at the first
  level in a list of its own; by `createParagraphBullets` alone, unchanged. A nested ticked item unticked by either:
  an open box at the first level. One item of a bullet list made a box: by the pair, that item alone; by
  `createParagraphBullets` alone, the whole list.
- **W4**: a new numbered item by an insert after the first, before the last and at the end, on lists from 1, from 5
  and with `)`: an item of the list, the numbers after it counted again from the list's start; an item's words
  changed by md2gdoc's requests: applied.
- **W5**: a row and a column added and filled in one batch, the last column deleted, the first body row deleted, a
  cell's words made bold, on TB-001 and a table of three columns: each applied; the model of a Doc takes none of the
  table's structure requests (since 2026-12-12 it takes them, PT-066 plan step 3).
- **W6**: a rule, a quote and a code block by the literal form after one newline and after two, and a literal code
  block holding a blank line and lines opening with a space and a tab: each applied, escaped text in the export. A
  word changed then, in the quote or in the paragraph before the rule: after two newlines, by md2gdoc's requests,
  applied; after one newline, and inside each code block, not sent: the writer planned the whole replace (`W8`, a
  paragraph the Doc holds as lines joined by a hard break).
- **W7**: under R2 above; `targetRevisionId` with the other edit sent before the batch and after it: both applied.
- **W8**: a footnote's words changed in its segment, and a footnote's reference deleted without its paragraph, the
  footnote gone with it: applied. A new footnote by `createFootnote` and its text by a second batch: applied; a
  second batch refused, HTTP 400, left `[^1]:` empty. An image line's literal form: escaped text. A hard break,
  U+000B, in an item and in a cell: applied, the cell's export holding the raw U+000B. Not measured: an image of an
  address Google cannot download, since Google would download from an outside address; an image's alt text, which no
  request sets.
- **W9**: after an untick by the pair, on TL-001 and on an ordered task list, the item stood in a list of its own; a
  word changed in it, a new item after it, which joined that list, and the tool's literal tick on it, each by
  md2gdoc's requests: applied.
- **W10**: md2gdoc's sync of a tick in the file against a word changed in the same item in the Doc: a conflict, exit
  2; each of the three answers, the file's side, the Doc's and a third text, then synced at exit 0, the next sync
  quiet, and a later Doc edit carried.
- **W11**: bold, italic and strikethrough set false, the code font and the link cleared, each on words not just
  inserted and on words inserted in the run: applied, the model of a Doc giving the same Doc and export for each.

### R7 - The merge

When both sides changed, the Doc's change is carried onto `local` by R5, then `merge3(local, file, carried)` with
PD-004's `pending` and `put_back()` as today; part 4 above is its measurement. Two additions: a place both sides
changed is no conflict when the two versions have the same reading; and a file holds unanswered markers only while
the state holds `pending` and the file has more marker lines than the file the conflict sync read; without
`pending` the marker lines are counted against `local`, so marker lines a file always held are text either way
(CB-511, TX-565). PT-071 is not removed: `merge3()` and `put_back()` are kept as they
are, so the fault with a line repeated many times is still in them, and the task stays open after the rebuild.

**Departure, 2026-12-08: the merge of rules 2 is `merge_b`.** This record accepted `merge3()` and `put_back()` as
they are; for rules 2 the build merges by `merge_b` instead, and rules 1 keeps both unchanged (`put_back()` and
`pending` also serve rules 2). Why: seven repair passes, each a fix to the writer or to the line merge with checks
after it, each closed the named fault and opened a narrower one. An oracle that follows each unit by an id found
thousands of faults in the line merge over `30,000` both-sides trials, and none in `merge_b` outside the named gaps of
place below (measured in the session that built it, not kept in the repository; the four fuzzes of
[tests/test_release_b.py](../../tests/test_release_b.py) hold `merge_b` to that oracle). Its rules:

- It reads each side's changes against the base's lines. Changes of the two sides that touch are one place, a
  conflict whose two sides are each side's own lines there; every other change is applied whole.
- On top, rules on units: two units added at one place are kept apart or are a conflict, never joined; no unit is
  joined or torn; a move against the other side's delete is a conflict. Likeness never makes a conflict, it only
  widens one, so two equal to-do items each ticked on another side merge.
- Its invariants, by name in its docstring: I1, exit 0 gives the base with every change of each side made, but for
  blank lines put between units; I2, each conflict answered by either side gives that side's text with some of the
  other's changes made, none touching one of its own; I3, no line twice; I4, a side unchanged gives the other's text
  byte for byte; I5, a conflict's markers read back as written. A conflict around a line of either side's own text
  that would read as a marker line is refused, exit 2, `conflict_unmarkable`, nothing written.
- The atomic rule (`_atomic`), I4's one exception: a table of the file's that holds a cell past its last column,
  which no Doc holds, is one whole. Where the Doc left that table the file's stands byte for byte; where the Doc
  changed it in any way, `sync` and `pull` give one conflict of the file's whole table against the Doc's, the file
  changed or not, and `pull --force` takes the Doc's side as R5 says. Following such cells row by row was tried
  and lost or moved cells.
- Every file written with conflict markers is checked against the texts before it is written (`_write_fault`):
  S1, the file's side of every conflict is the file's text there; S2, no conflict cuts a unit, a table or a
  tight list. A stop's write that fails is widened to whole units, then up to `STOP_GROWS` (3) more on each
  side; one that still fails, and a merge's conflict that fails, is one conflict of the file's whole text
  against the Doc's (`_last_resort`), written against the Doc's own text with S1 alone holding where S2 fails
  there too.
- R5's one whole stop, a Doc emptied of words, is exit 3, `refused_doc_emptied`, nothing written, naming
  `md2gdoc pull --force` and `md2gdoc sync --replace`.
- The same-reading rule is `same_reading_kept`, run after `merge_b` (test `SameReading`, with a crash between the
  Doc's write and the state's).

Known gaps of the merge, each pinned by a test so that a change shows: `KnownGapNearMoves`, the place of a unit both
moved and edited, and crossing moves with an edit, where every line is there once in an order neither side made; the
place of a unit moved that the two sides' diffs read as moves of different units (P5), the same; in the same test,
a list the Doc joined written apart by the carry, so a tight list comes out loose; `KnownGapJoinDoubled`, a
Doc's join of two list items met by a line the file put between them: a conflict whose file side holds one item
twice, nothing lost. The carry's own gaps are `KnownGapCarry`'s ([PT-066](../work/PT-066.md)). The proof is four
seeded fuzzes of both sides changed in [tests/test_release_b.py](../../tests/test_release_b.py), `BothSidesFuzz`,
`MixedBothSidesFuzz`, `InUnitFuzz` and `BreakerFuzz`, whose oracle follows each generated unit by an id through every
edit and move; none of it is measured live.

### R8 - The footer is found by one rule

The footer is the label on a line of its own and three bullet items under it. It is the tool's in two cases only:
**its address is this Doc's own**, wherever it stands; or **it is a paragraph and a list at the margin, outside
code, and nothing follows it but list items put right under its list**. What follows it is body, and the next
write puts the footer back at the end. Measured: the rule and 0.1.0 differ on 3 files (FT-003, FT-564, CB-510:
body by the rule); the footer is found in all 2,534 exports of a Doc with one, in 102 with body under it. The
record masks every Doc id, so the first clause is proven on a live Doc in step 3. The footer write that differs
with the shape of the Doc's id is 0.1.0's own: here the footer is a unit like any other, written by R6 from its
reading, with the id taken from the state file. No script here measures that difference, so it is a hole below.

### R9 - What is refused, what is warned, and the Docs of release 0.1.0

**Amended by PD-006, 2026-12-12:** the take-over stays a whole replace, and under `edits_only` still waits for
`--replace`; `edits_only` no longer changes how an edit is written ([PD-006](PD-006-smallest-block-replace.md)).

**Amended 2026-12-23 ([PT-085](../work/PT-085.md)):** "the frozen paths first" below no longer holds where the Doc
has not changed. On a state of rules 1 holding no `taking_over`, no pending conflict and no markers, a `sync`, `push`
or `auto FILE --run` first takes the settled read, and where the Doc reads as its snapshot and none of the take-over's
reasons to decline holds (`edits_only` without `--replace`, the Docs API off, a pending suggestion, one more export
other than the read), it makes the take-over at once from the file as written (`_at_once()`): the frozen paths are not
run, so the file is not written again in their normalized form, which dropped its escapes, its table alignment, its
hard breaks and its nested lists' indent, and the Doc is written once where it was twice. Of the file only the
footer is written, as the frozen `sync` writes it; `push` writes none of it. A dry run says the take-over it would
make. Where the Doc changed, or a reason to decline holds, the frozen paths run first as below, and where they write
the file again the run prints the diff of that write (`_rewritten()`); a merge by rules 2 on a state of rules 1 is a
new design, not this fix (the case is in [PT-076](../work/PT-076.md)). Offline: `TakeOverKeepsTheMd` in
[tests/test_release_b.py](../../tests/test_release_b.py), `TakeOverGuard` in
[tests/test_writer.py](../../tests/test_writer.py). The request is the take-over's one whole replace, as measured by
the live run's M6; nothing new is sent. The refusal of U+0000 and the other control characters "before any call to
Google" that the next paragraph states is not in the code as of 2026-12-23: a search of
[md2gdoc.py](../../md2gdoc.py) found no such refusal, so neither way of the take-over has one to keep.

**Amended 2026-12-28 ([PT-088](../work/PT-088.md), PLR-20261224-03):** the refusal of the next paragraph is in the
code (`control_refused()`). Before any call to Google, `init`, `sync`, `push` and `auto FILE --run` read each file
of the group, and where one holds U+0000 or another character below U+0020 but tab, LF and CR they exit 3, reason
`refused_control_chars`, nothing written on either side and the state file as it was, of a state of rules 1 or 2
alike and before any upgrade. The message names the file, its first five lines holding one, the first character
and how many lines hold one, and prints a command that makes a vertical tab or a form feed a space and removes the
others in place, perl's on macOS and Linux and the running Python's on Windows (`clean_command()`). `init --doc`,
`pull` and `status` send no text of the md and are not refused; `status` says the next sync would be. md2gdoc
writes none into an md itself, so only a character a person typed is refused (`controls_taken()`): U+000B, which
Google's export gives for a hard break in a code block or a cell (the live run's W8), becomes a line break in code
and a space elsewhere, U+000C a space, the others are removed, in what a state of rules 1 reads of the gdoc, in the
gdoc's text the carry of a state of rules 2 takes and in what `init --doc` writes. The export the writer, its
guards and the snapshot of a state of rules 2 read stays Google's, so a hard break the gdoc holds in a cell is kept
by an edit beside it; a whole replace, the upgrade included, makes it a space, since an md cannot hold a line break
inside a table cell. Before it, the frozen paths wrote the U+000B into the md (the record's tool layer
after D12, D21 and D22 of 13 CB cases and D12 of TB-001 and TB-558, 43 commands), and so did `init --doc`; a state
of rules 2 carried a U+000B in code as a line break but kept a U+000C in code and every other one raw. Offline:
`ControlCharacters` and `ControlsTaken` in [tests/test_release_b.py](../../tests/test_release_b.py), `Control` in
[tests/test_release_a.py](../../tests/test_release_a.py): 125 recorded commands of an md that holds one refused, the
43 that wrote one now writing none, and the 43 syncs after those, run from what is written now, 30 in sync as
recorded and 13 the recorded whole replace, sending none.

Before any call to Google, exit 3 naming the line: U+0000 and a control character below U+0020 other than tab, LF
and CR (TX-008, CB-309 raw). Warned at `init`: U+E907, a lone CR in code, a file of more than 10,000 paragraphs.

**Amended 2026-12-28 ([PT-089](../work/PT-089.md), PLR-20261224-03):** the upgrade, this record's take-over, is a
whole replace, so it follows `avoid_whole_replace` ([PD-006](PD-006-smallest-block-replace.md), PT-063). While that
option is true, the default, a `sync`, `push` or `auto FILE --run` on a state of rules 1 holding no `taking_over` and
not given `--replace` is refused before the upgrade made at once and before the frozen paths: exit 3, reason
`refused_upgrade`, nothing written on either side, the state file as it was, a state file 0.1.0 wrote without
`rules` too, whose refresh by `load_state` is not saved then, a dry run the same refusal, and `status` saying it with
the Docs API on; the message names the two ways on, `md2gdoc sync --replace FILE` and `avoid_whole_replace: false`
(`_unasked()`). An `edits_only` file is refused the same, since the frozen paths would write its md again in their
form. Given `--replace`, or with the option false, the upgrade is made as the paragraphs here say, in the same run.
Two cases go on as before: an md holding conflict markers, which the frozen paths refuse in their own words, and a
Doc the Docs API cannot read, which no upgrade writes, synced by the frozen paths; one `documents.get` before the
refusal tells it, its only call to Google. An upgrade begun and cut short (`taking_over`) is finished as before, a
mark that a release before this one wrote unasked included. So the whole replace "that sync then makes" below,
after a sync that ends in sync on both sides, is made only by a run that asked for it. Offline: `UpgradeAsked` in
[tests/test_release_b.py](../../tests/test_release_b.py); nothing new is sent to Google.

**Take-over.** Release B keeps every path of release A in the file, frozen, for a state file of rules 1: those
are 0.1.0's paths with A's fixes. Such a file is synced by those paths until a `sync` ends in sync on both sides; that
sync then makes one announced whole replace from the file as written and the state becomes rules 2. As built,
`_take_over()` (2026-12-08) makes that announced whole replace, the comments carried over, and is refused under a dry
run, under `edits_only` without `--replace`, without the Docs API, and where one more export is not the settled
read's. On 2026-12-08 it was off (`TAKE_OVER`), so no user state reached rules 2 until the live re-recording of the
tool layer; offline, with it on, the record's tool layer syncs as the carry is measured to (`TakeOverTurnedAround`).
As built 2026-12-09: `TAKE_OVER` is on, after the live run's M6 took twelve Docs over, four cases on three Docs each,
each made by `init` of rules 1 with two comments, both comments carried each time
([tests/roundtrip/live/README.md](../../tests/roundtrip/live/README.md)). `init` makes a state of rules 2
(`_init_b`, `_attach_b`). On a state of rules 1, `sync`, `push` and `auto FILE --run` run the frozen paths first;
where that ends at exit 0 with both sides in sync, the take-over follows in the same run (`_taking_over`), reason
`taken_over`; `pull` and `status` never take over, and a conflict, a refusal or `--dry-run` leaves rules 1. Not
taken over, with a line saying why: also while the Doc holds a pending suggestion, where a side changed, or where the
read does not settle. A take-over is two writes, the Doc and then the state, so before the first the state of
rules 1 gets the key `taking_over`; a run that finds it finishes the take-over, or, where the Doc reads as neither
the text before nor the text sent or the key cannot be read, writes nothing and exits 3, the one way out `sync
--replace`, announced as overwriting the Doc's changes since; `pull` refuses while the key stands (`TakeOverCutShort`;
the coarser rule, after two repairs that carried a person's edit across the cut lost file content). With the Docs API
off, `init` makes a state of rules 1 and the take-over waits for a run that finds it on. So a
changed Doc is pulled by the
frozen paths first, by the release the user has. A file under `edits_only` is never replaced without being asked:
it stays on the frozen paths until a run given `--replace`. The frozen paths go in the release after B, and
there a state file still of rules 1 is exit 3 at every command, naming the two ways on: a run given `--replace`,
or release B. Its limit
is 0.1.0's own: 0.1.0 reads 399 of the recorded Doc edits as in sync, 359 of them with an unchanged export, and
the others a page or section break, which the replace removes.

### The config file

**Amended by PD-006, 2026-12-12:** the `replace` values of `tick`, `new_block`, `footnote` and `image` go; no option
asks for a whole replace ([PD-006](PD-006-smallest-block-replace.md)).

- **One file** for every synced file (PLR-20261207-03): `config.yaml` in the config directory, as `config_dir()`
  finds it. It lists every option with its default, and each other value as a commented-out line under it. A
  config file beside each markdown file is the rejected option.
- **Per file**: `footer`, `edits_only` and any other option set for one file are keys of its state file. **A flag
  is of its run alone, but at `init`, which writes it as the file's key**, as `--no-footer` and `--edits-only` do
  today. Later the key is written by the flag with `--save`, `--tick replace --save`, and removed by
  `--tick default --save`, so the config file rules again. `--save` is new and is this record's proposal; not built
  2026-12-08: no flag sets `tick` (`settings`).
- **Precedence**: a flag of this run; the environment (`$MD2GDOC_ACCOUNT`); the state file; `config.yaml`; the
  built-in default.
- **Who writes it**: the tool, complete, at the first command that finds none and may write; a dry run and
  `status` write nothing. As built 2026-12-08 (`configure`, called by `main` before the command runs):
  `init`, `pull`, `push` and `sync` without `--dry-run` write it, even where the command then stops before reaching
  Google; `status` and `auto` only read it; a test's fake Drive neither reads nor writes it. An upgrade appends new
  options and touches no other line.
- **Parsing, under PD-002**: the script reads it itself. A line is empty, a comment, a `---` or `...` line, or
  `key: value`, where a value ends at a ` #` and loses one pair of quotes around it. **No line of it is ever exit
  3**, since one bad line would stop every synced file: a line of another shape, an unknown key and a value the
  key does not have are each a warning naming the line, and the default is used.

| Option | Values | Default | Today |
| --- | --- | --- | --- |
| `account` | a profile's name | `default` | `--account`, `$MD2GDOC_ACCOUNT` |
| `scope` | the names in the script's `SCOPES` | its first | `--scope` |
| `footer` | `true`, `false` | `true` | `--no-footer`, the state key |
| `edits_only` | `false`, `true` | `false` | `--edits-only`, the state key |
| `tick` | `literal`, `replace` | `literal` | new, for a tick and for `[-]`; an untick is by requests under `literal`; today a whole replace. Built 2026-12-08 and read by the writer of rules 2 alone, which no user reached until `TAKE_OVER` was turned on 2026-12-09 |
| `new_block` | `literal`, `replace` | `literal` | new, for a new or moved code block, rule or quote; today a code run or a whole replace. Not built 2026-12-08: a line setting it is a warning, not read (`NOT_BUILT`) |
| `footnote`, `image` | `requests`, `replace` | `requests` | new; today a whole replace; `replace` keeps an image's alt text. Not built 2026-12-08: a warning, not read (`NOT_BUILT`) |
| `read_gap` | seconds, 2 to `60` (2026-12-08; another value is a warning and the default stands) | `2` | new, R1; built 2026-12-08 |

The count of tries is no option: R1's way out needs all five.

### The build order

Only one cut gives every release a whole read path and a whole write path: the reader, the carry and the writer
ship together, because the carry needs the Doc in the form Google gives the file as written, and 0.1.0's edit
path cannot push to a Doc in that form.

1. **Release A**: R1, R8, R7's marker rule, and one change that is no rule of this record: 0.1.0's `normalize()`
   is given the snapshot's own fences first, and the stored `local` only where that reading is not the snapshot,
   in place of the file as it is now, and a write is planned with the file's fences, which ends cause 2. The state
   stays rules 1; every path is 0.1.0's.
2. **The write-side pilot**: done 2026-12-07, 52 measurements each on two Docs, 104 Docs of the about 850 the
   maintainer allowed for step 3. R6 and the task-list outcome are written from it.
3. **Release B**: the reader, R2, R4, R5 and R7 ported from the simulation and proven by it; then the writer of
   R6, the config file and take-over, beside the frozen paths of 0.1.0; then the tool layer recorded again, with
   R6's holes W1 to W11 in it. Release 0.2.0 is A and B together (PLR-20261207-05). As of 2026-12-08 the reader,
   the carry, the merge, the writer, the config file and take-over are built and proven offline, take-over off; the
   re-recording is not run. As of 2026-12-09 take-over is on, and the live run measured the holes in part (R6, "As
   measured 2026-12-09") and the record's tool layer in a first slice only (its item M5).

| Fault of 0.1.0 | Release A | Release B |
| --- | --- | --- |
| Acts on a one-off read, 115 | better: all rejected | same as A |
| Conflict after an edit of the file alone, 64 | better: 62 gone | same as A |
| Footer taken from body; markers refused for good | better | same as A |
| Second sync not quiet after exit 0, 129; whole replace after a Doc edit, 104 | same, but 12 recorded second syncs after a Doc edit are now in sync (`unchanged`), and 3 first syncs after a file edit, of a fence's language alone (F27), no longer write the Doc (`held`), in [tests/test_release_a.py](../../tests/test_release_a.py) | better, by R2 |
| A Doc edit written into the file | same | 0 wrong of 2,468; 39 conflicts and 145 stops where 0.1.0 wrote a line |
| A push replaces the whole Doc | same | better where R6 names a measured way; the whole replace stays for R6's holes |
| A tick made in the file | same | by default an open box with `[x] ` as text, and no whole replace; the table under R6 |

### What proves each rule

| Rule | Proven now, with no network | Not proven; where it will be |
| --- | --- | --- |
| R1 | Every stored pair accepted, every one-off rejected | A gap under 2 seconds; other code fonts |
| R2 | An unwritten Doc reads the same at the second sync. The reply's revision id against the next read, on the pilot's batches. In code since part 1 of release B (`Commands`) | A person as the other writer (W7). 2026-12-09: W7 with an API edit standing for the person (R2) |
| R3 | The pairing table | The whole simulation with the tool's reader |
| R4, R5 | The measured properties; the plants; two edits together; the pilot's real chains and its other writes, part 6 | A person's own Enter, hand steps H1 to H8; a table cell with two changes in one sync |
| R6 | Each row of its table by the measurement it names; the tick's literal form on its way back, part 6. Since 2026-12-08 the writer on the model of a Doc: `Proof` in [tests/test_docmodel.py](../../tests/test_docmodel.py); `Fuzz`, `Record`, `Rules` and `Plants` in [tests/test_writer.py](../../tests/test_writer.py) | Every row as md2gdoc sends it to Google, and holes W1 to W11, in the re-recording of the tool layer. 2026-12-09: the live run, in part (R6, "As measured 2026-12-09"); not run: W1's hand steps, an image of an outside address, and the record's tool layer past M5's first slice |
| R7 | Part 4, on 10 cases a scenario: the carry and `merge3()` as they are. Its two additions have no code in the simulation. Since 2026-12-08 `merge_b` by four seeded fuzzes and the repairs' tests in [tests/test_release_b.py](../../tests/test_release_b.py); the same-reading rule by `SameReading` | The same live, on every full case |
| R8 | The second clause on every file | The first clause: the record masks ids. The footer write by the id's shape. 2026-12-09: the live run's M8 wrote the footer on live ids, two measurements on two Docs each: every write took the whole replace (`W11`), which the build then changed (R6, "As built 2026-12-09") |
| R9 | Since 2026-12-08, offline: `TakeOverTurnedAround` in [tests/test_release_b.py](../../tests/test_release_b.py), `TakeOverGuard` in [tests/test_writer.py](../../tests/test_writer.py) | A take-over live on a copy of a 0.1.0 Doc with comments. 2026-12-09: the live run's M6, twelve Docs, four cases on three Docs each, made by `init` of rules 1 with two comments each, taken over, both comments carried; not a copy of a Doc a user synced with 0.1.0 |
| Config | Since 2026-12-08: `Config` in [tests/test_writer.py](../../tests/test_writer.py), a file written, read back, upgraded and read with bad lines | Nothing live. 2026-12-09: the live run's M7, written, read back with a key taken out and that key appended, and a tick synced under `tick: replace` |

Also unproven: an added unit with a style or a link, which the record lacks; a file group (FG-001 holds none); the
check on the tool's own reader. The judge allows a difference the file already had from the last export only as
the very same difference, and that allowance is its weakest point.

### By feature

"Comes back" is Google alone on the file as written. How many Doc edits are carried, by feature, is in the
results file.

| Feature | Comes back from Google as | Only the file holds |
| --- | --- | --- |
| Code block | A code block, lines byte for byte; a fence in a list or quote moved to the margin (CB-001, CB-018 raw) | Fence, indent, info string; but the Doc holds a language as Google names it, `python` as `py` (`held`, `CODE_LANGUAGE`, 2026-12-08) |
| Paragraph | One paragraph, lines joined by a space (PA-001 raw) | Wraps, blank lines, CRLF, byte order mark |
| Heading | ATX, text in bold (HD-001 raw) | Setext, closing hashes, its own bold |
| Emphasis, strikethrough, code span | `**`, `*`, `~~`, the span (EM-001 raw) | `_`, one `~`, backtick count |
| Link | An inline link; a relative target gets `http://` (LK-573 raw) | The spelling, a label, a title |
| Image | A `data:` address (IM-001 raw) | The address; but the Doc holds its picture, so a changed address is a change of the Doc (`held`, 2026-12-08) |
| List, task list | Items, numbers counted again; `[-]` as `[ ]` (LI-001, TL-003 raw) | The `-` of a resolved box, each number after the first; the Doc holds the bullet character, the delimiter and the start number (LI-004, LI-006, LI-007 raw; `held`, 2026-12-08) |
| Block quote, alert | One quoted paragraph (BQ-001, AL-001 raw) | The marks per line |
| Table | The table (TB-001 raw) | Padding |
| HTML | Text without tags, `<b>` as bold (HT-001, HT-002 raw) | Every tag |
| Footnote, math | Moved to the end; escaped text (FN-001, MA-001 raw) | Label, delimiters |
| Front matter | A rule and a heading of its lines (FM-001 raw) | Its lines |

### Content and formatting

- **Content, on both sides**: what a reading holds: the words in order, their unit, its kind, a box's state, a
  link's target, what is bold, italic, struck or code. No command changes any of it on its own; PT-064's test is
  R5's check after every exit 0. The literal form is the one place the design knowingly leaves the two sides
  different.
- **Content, in the file alone**: the file-only parts. They never leave the file.
- **Formatting**: the file's lines beyond the reading. A command changes them only inside tokens a person changed
  in the Doc, or around them where the tokens alone cannot be written.

### Open choices

1. **A tick made in the file**: `literal` stands as decided (PLR-20261207-02); the decision and the whole outcome are
   under R6, "A task list, the whole outcome", for the maintainer to keep or turn.
2. **The marks of step 4**: a soft break sent as written; HTML sent as written; a comment and front matter kept
   out of the Doc; a resolved box shown open.

## Consequences

- [PD-001](PD-001-own-script-whole-document-replace.md) is narrowed: the own script, the snapshot as the base and
  the export as the sign of a change stand; the merge on normalized text, the code run and the whole replace as a
  push's own choice go.
- [PD-002](PD-002-architecture-direction.md) stands: the reader and the config parser are written in the one file.
- [PD-003](PD-003-file-group-one-joined-text.md) and [PD-004](PD-004-resolved-conflict-moves-the-base.md) stand,
  on the file's own text.
- `push_form()`, `replay()`, `normalize()`, `split_footer()` and the code run stay frozen through release B for
  state files of rules 1, and go in the release after it; `merge3()`, `put_back()`, the commands and the exit
  codes stay. Departure, 2026-12-08: a state of rules 2 merges by `merge_b`, not `merge3()` (R7). Departure,
  2026-12-28 ([PT-059](../work/PT-059.md)): `split_footer()` reads the footer's heading label too, of level 1 to 5,
  and the old paragraph label as before; a state of rules 1 still writes the old paragraph label on both sides
  (`rules_1_label()`), so its frozen paths read and write what they did.
- A Doc edit the tool cannot place is a conflict on its units where today it is a line written in the Doc's
  shape: 1.7% of ordinary edits, measured.
- [tests/roundtrip/design/](../../tests/roundtrip/design/) stays in the tree as the reference; step 3 keeps its
  numbers.
- [chadkit/language.md](../language.md) holds rows for settled read, unit, token, stretch, stop, file-only part,
  the check, take-over and config file, and the meanings of whole replace, literal form, state file, rules
  number and snapshot under these rules, each saying what is built (updated 2026-12-08; on 2026-12-09 for
  `TAKE_OVER` on).
