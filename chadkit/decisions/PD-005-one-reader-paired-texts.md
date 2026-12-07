---
status: proposed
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
  `uv run` on [sim.py](../../tests/roundtrip/design/sim.py) runs it all in about two minutes and writes
  [results.txt](../../tests/roundtrip/design/results.txt). The builder ports it into the one file with the tool's
  own reader and must reproduce that file's numbers.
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
   that agree, each held against the `documents.get` read right before them** (R1).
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
   **and none of it is built before a pilot records what Google answers.**
7. **Merge.** A new merge on units. **`merge3()` and `put_back()` as they are, on the file's own lines** (R7).

## Decision

### The measured properties, which step 3 must keep

Every applied Doc edit of the raw layer whose export changed, carried into the case's file (results file, part
1). The run fails when either row differs from the computed one.

| | carried | unchanged | conflict | stopped by rule | wrong | all |
| --- | --- | --- | --- | --- | --- | --- |
| All edits | 2,229 | 54 | 40 | 145 | 0 | 2,468 |
| Ordinary edits: word changed, line or paragraph added or deleted, split, join (D01-D09, D16-D20) | 1,505 | 4 | 26 | 15 | 0 | 1,550 |

- **Wrong is 0 under a judge that is itself proven.** The judge reads with mistune and asks, in order, whether the
  file's list of changes is the Doc's: on words and block marks; then word by word on what the change did to the
  word's styles, to its target, and to the kind of its block (quote depth, list type and depth, heading level,
  info string); then on file-only parts, bytes and spaces. It reads the file's side as it is: bold written into a
  heading is bold the file gained, which is how the two wrong carries of the last round are now caught (HD-001,
  HD-515 raw D28, fixed in the reader).
- **45 planted faults**, each run over all 2,468 edits: every edit a plant changes is stopped by the check or
  judged wrong. None passes both, but for the allowances the table names, each a file with the same reading, and
  for the blind spot of the next point; a plant that changes nothing fails the run. Two plants bite only on made-up
  edits, which the run adds: a word
  that needs an escape, a unit moved. One fault is not planted: an added unit that loses its styles, since no
  added unit of the record has any.
- **A unit the Doc did not touch keeps its bytes**, and the judge holds it: a line changed in form alone, a
  marker, a number, an underline, an info string, is wrong unless the Doc made a change of form to answer for it.
  **It has a blind spot**: such a fault made after the check is not seen where the same run of lines holds a
  changed word, or where the Doc's own change is one of form. Three plants show it: bullet markers rewritten
  pass on 75 of 398 edits, numbers reset on 16 of 98, an underline made a `#` on 3 of 24. Planted before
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
- **Two edits together** (part 3; the second export is put together by lines). As two syncs, the file and the
  snapshot being what the first left: 5,842 of 5,842 second syncs clean. As two changes in one sync: 2,921 pairs,
  2,868 clean, 52 conflicts, 1 stopped by rule, none wrong. The conflicts are the price of a rule added after
  the last review found an info string overwritten there: units deleted and units added side by side stop
  their stretch, since which became which is not sure (48 of the 52; of the others, three fail the check and one
  stops on the footnote rule). That stop and the one counted as stopped by rule misfire: the Doc made no footnote
  and no image there, an added unit already held it (D09 with D20 on FN-001 and IM-001). In 2,838 the
  file is byte for byte the file two syncs give; the other clean ones differ in form where an item or a heading
  is split beside another change: an empty line between the halves, a setext underline kept on the second
  half. In three the `-` of a resolved box stays on one half only (TL-513 raw D06 with D02, D04 and D08), where two
  syncs keep it on both: a file-only part lost, which the judge does not see and step 3 must close.
- **Both sides changed** (part 4), the Doc's edit carried onto the file as it was, then `merge3()`: F61 10 of 10
  merged; F62 10 of 10 a conflict with both versions; F63 and F66 10 of 10 merged; F64 6 conflicts, the other 4
  Doc edits refused by Google; F65 9 merged and 1 conflict (LK-001: Google dropped the link on the new word).
- Of 76 changed units wrapped over lines, 73 kept their wrap.

Step 3 puts the tool's reader in place of the stand-in and runs the same simulation: wrong stays 0, no plant
passes beyond what is named above, ordinary conflicts stay at or under 2%, the list of rules that stop does not grow.

### R1 - A settled read

A command reads `documents.get`, then `files.export` twice, at least `read_gap` seconds apart. The read is
*settled* when the two exports agree byte for byte and pass two counts against that `documents.get`: a run in
Roboto Mono outside a code block needs an unescaped backtick outside the export's fences; and the export holds no
fewer fence lines at the margin than `documents.get` holds pairs of U+E907. Else all three are read again: five
tries at most, so up to five `documents.get` and ten exports. When no try settles and all ten exports agree byte
for byte, they are taken as the Doc's with a warning; otherwise exit 1, nothing written. Measured: every stored pair
accepted, all 115 one-off reads rejected.

A push by edits carries the `requiredRevisionId` of that `documents.get`. `files.update` has no such guard: before
a whole replace one more export is read and must equal the settled read, else exit 3.

### R2 - Each side is compared only with its own last text

The state file holds two texts and nothing computed: `local`, the file's body as the command read or wrote it, and
`snapshot`, the Doc's body as a settled read gave it. The rules number becomes 2. The file is read and written
byte for byte.

- The file changed if and only if its body differs from `local`; the Doc if and only if its settled read differs
  from `snapshot`. The two sides are never compared with each other.
- **The state moves only over what the command can account for.** After a write to the Doc, the settled read after
  it is stored only when it differs from the read before in the units the command wrote and in no other unit's
  reading. Otherwise the state stays, the command says so, and the next sync merges. This sentence has no model
  and no measurement; the pilot's rows 1 to 6, 8 and 9 are where it is first tried.
- Before a command writes the file it reads it again; other bytes than at its start are exit 3.

Measured: of 5,095 second syncs that read an export, 5,085 read the settled export after the first sync byte for
byte; in the other 10 the scenario writes the Doc between the two.

### R3 - One reader

One function reads markdown, for the file and for the export. It gives a flat list of *units*, each a leaf block,
with its **kind** (type, level or list type, box, quote depth, list depth), its **tokens** (a word, one other
character, a space or a break, each with styles and target; in code a token is a line), its **lines** as written,
and its **file-only parts**: a comment, a tag, a link title, a definition line, an info string, the `-` of a
resolved box, front matter.

Four readings are rules: `- [-]` is a box in the state *resolved*, which Google shows open; **bold in a heading is
never in the reading**, since Google shows every heading in bold; the tags `<b>`, `<i>`, `<s>`, `<code>` and
their long names read as styles; an HTML block's reading is its text without tags.

**The reader need not be right, only the same on every text.** A construct it misreads is a unit whose file words
and Doc words differ, and R4 and R5 then pair it loosely or stop. The stand-in is markdown-it-py; all but 68 of
the 13,516 units of the 551 imports pair by the same words. The tool's reader follows CommonMark for blocks,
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

For each step, on the file unit paired with the Doc's, as [carry.py](../../tests/roundtrip/design/carry.py) does it:

- **Changed.** The two exports' tokens are diffed and each difference is applied to the file unit's own tokens:
  new words take the style and target the file has there, and only a style or target the Doc changed is changed.
  So a relative target is never carried back (LK-573 raw D01). The lines are written the first of three ways
  that passes the check: the changed tokens alone; with the marks around them; the unit's text whole.
- **A box whose state the Doc changed takes the Doc's state**, `[-]` included. **Code** goes line by line with the
  file's indent. **Deleted, split, joined, moved** units are the file's own lines cut, joined or moved, so what
  only the file holds goes along. **Added** units are written from their reading, after the file unit paired with
  the nearest paired Doc unit before them.
- **Bytes.** A line the carry did not write keeps its bytes; a written line takes the file's usual line end.
- **The check.** The carried file is read again and must be, unit for unit, what the file was with exactly those
  steps, with no file-only part lost but with a unit whose words are gone from the Doc.

**A stop never blocks the rest.** A step that cannot be carried, by the check or by a rule, stops its stretch;
every other stretch is carried and written. The stopped stretch is written into the file as one conflict between
the merge's markers, exit 2, with `pending` as PD-004 has it. A stretch that fails alone can pass inside a
longer one, where the Doc's change reads as other steps (8 of the 514 pairs below, none judged wrong):

- **Above `=======`**: the file's own lines of the units paired with the stretch, first to last.
- **Below**: the Doc's new units written from their reading, so with no escape and no heading bold of Google's,
  and with the file's own target wherever the Doc did not change it; a code block, a table row and a unit holding
  an image are the export's lines. Nothing where the Doc deleted the units.
- **Where no file unit is paired**: after the file unit paired with the nearest paired Doc unit before the
  stretch, around the file's unpaired units that stand there.
- **What the person does next** is what he does with any conflict: keeps a side or writes the unit, removes the
  markers, syncs; the file's unit then goes to the Doc. `pull --force` takes the Doc's form whole instead.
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
3, nothing written, naming `pull --force` to take it and `--replace` to send the file.

Measured: the 110 stopped edits give 133 conflicts, each file outside its markers line for line the carried
file. Of 514 pairs of a stopped edit and a clean one in one sync, 172 stand apart and in all 172 the clean one is
carried; in 334 the two are one stretch and stop together, which the record's three-unit files make common and a
real file makes rare. An image kept in the Doc and out of the file is not possible: the two sides may not differ
quietly.

### R6 - A file change is written inside the Doc's element; nothing of it is built before the pilot

`init` and a run given `--replace` send the file as written. Every other push writes only the units the file
changed, by requests planned against the `documents.get` of R1, in one `batchUpdate`. **The general rule
(PLR-20261207-02): wherever a change has a way to be written without a whole replace, that way is the default and
the whole replace is the option.**

| Change in the file | Default | Option |
| --- | --- | --- |
| Text in a paragraph, heading, item or cell | The smallest text change, then its styles | - |
| A code block the Doc holds | Its text between the two marks U+E907, never one mark alone (CB-017 raw D07) | - |
| A table | Cell text, `insertTableRow`, `insertTable` | - |
| A new paragraph, heading or item | `insertText` and the paragraph's style; how many newlines is pilot row 3 | - |
| A footnote | `createFootnote`, then its text in a second batch | whole replace |
| An image with a public address | `insertInlineImage` | whole replace |
| An image with any other address; a new code block, rule or quote | The literal form: its source as text | whole replace |
| A box ticked or unticked | The literal form, `[x]` as text in the item (decided, PLR-20261207-02) | whole replace |

With `edits_only`, an option's whole replace is exit 3. The request list was read 2026-12-07
(https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/request): it has no request for a
box's state, a rule or a code block; an image's address must be public and at most 2 kB.

**This rule has no code and no measurement, and the daily task list goes straight through it.** So step 3 opens
with a pilot recording, before any writer is built: fixed requests sent by the recorder, the reads taken, and
each answer written into this record before the rule it decides is built.

| # | Sent | On | Read | Decides |
| --- | --- | --- | --- | --- |
| 1 | `[x] ` as text at the start of an open box's item | TL-001, TL-003, a list of one-word items, one of two-word items | Export, `documents.get` | What a literal tick exports as, and so whether R5 can read it back |
| 2 | Strikethrough over a box's item | The same four | Export | Whether a struck item exports as `- [x]` or can be read as one: a third value for `tick` |
| 3 | A new block by `insertText`, with one newline and with two | PA-001, LI-001, CB-001, HD-001 | Export | Which gives a block of its own |
| 4 | `createFootnote`, then its text; and the first batch alone | PA-001, FN-001 | Export | The footnote default, and what half of it leaves |
| 5 | `insertInlineImage` | PA-001, IM-001 | Export | The image default |
| 6 | By the literal form: a tick (`[x] ` put in), an untick of a literal tick (it is taken out), `[ ]` made `[-]` (`[-] ` put in), a ticked line moved (deleted and written again). By a whole replace: the same four, and an untick of a real tick, which has no literal form | TL-001, TL-003 | Export, then a second sync's reads | Whether the second sync is quiet and whether R2 can account for the read |
| 7 | Edit A, a read, edit B on the same unit, a read | 10 cases, 3 pairs of ordinary edits | Exports | The carry on a real chain, run through the simulation |
| 8 | An edit put between `documents.get` and the `batchUpdate`; and one put between the `batchUpdate` and the read after it | PA-001, TL-001 | The status and the error; the read | Whether a refused revision is read again and planned again, or exit 3; and R2's "the state stays" |
| 9 | The literal form of a new code block, of a rule and of a quote | PA-001, CB-001 | Export | What each exports as and whether R5 reads it back as the file's unit |
| 10 | A unit moved in the Doc: deleted and put in again elsewhere, a paragraph and a list item | PA-001, LI-001, TL-001, FN-001 | Export | The move, which no recorded edit shows |
| 11 | Text put in the Doc that needs an escape in the file: `*a*`, `_b_`, `[x]`, a backtick | PA-001, EN-002 | Export | How the export escapes it, and that the carry writes it escaped |

The pilot takes 84 Docs, a new Doc for each case of each row and each way sent, of the about 850 the
maintainer allowed for step 3. Rows 1 to 6 and 9 each end with the settled read after a write, which is R2's
"differs in the written units only"; row 7 edits the Doc itself and measures the carry, not R2; R2's "the state
stays" is the second half of row 8.

**The task list under the default, said plainly.** `init` sends the file as written, so every box ticked at
`init` is a real tick in the Doc. With `tick: literal`, every tick made in the file after that shows in the Doc
as an open box with `[x]` as text, so the Doc mixes real ticks with literal ones. A ticked line moved in the file
becomes one too, since the moved item is
written again. The Doc's content then differs from the file's while sync says quiet, which touches PG-04. What a
literal tick exports as is unknown; if it is `- [ ] \[x\] text`, made-up runs give a conflict whenever a person
deletes the literal or ticks the real box in the Doc, a one-word item pairs with nothing, and a moved literal item
writes the escaped text into the file. Unsaid by any rule: `[ ]` made `[-]` in the file, an untick of a really
ticked box, a ticked line moved in the file. The pilot's rows 1, 2 and 6 answer these. If a struck item exports
as a tick or can be read as one, strikethrough is a third way with no whole replace. **The default is the
maintainer's to keep or turn after the pilot**; this record does not change it.

A tick made in the Doc comes back through the export either way (TL-001 raw, hand step H8), and R5 carries it.

### R7 - The merge

When both sides changed, the Doc's change is carried onto `local` by R5, then `merge3(local, file, carried)` with
PD-004's `pending` and `put_back()` as today; part 4 above is its measurement. Two additions: a place both sides
changed is no conflict when the two versions have the same reading; and a file holds unanswered markers only while
the state holds `pending` and the file has more marker lines than the file the conflict sync read, so marker lines
a file always held are text (CB-511, TX-565). PT-071 is not removed: `merge3()` and `put_back()` are kept as they
are, so the fault with a line repeated many times is still in them, and the task stays open after the rebuild.

### R8 - The footer is found by one rule

The footer is the label on a line of its own and three bullet items under it. It is the tool's in two cases only:
**its address is this Doc's own**, wherever it stands; or **it is a paragraph and a list at the margin, outside
code, and nothing follows it but list items put right under its list**. What follows it is body, and the next
write puts the footer back at the end. Measured: the rule and 0.1.0 differ on three files (FT-003, FT-564, CB-510:
body by the rule); the footer is found in all 2,534 exports of a Doc with one, in 102 with body under it. The
record masks every Doc id, so the first clause is proven on a live Doc in step 3. The footer write that differs
with the shape of the Doc's id is 0.1.0's own: here the footer is a unit like any other, written by R6 from its
reading, with the id taken from the state file. No script here measures that difference, so it is a hole below.

### R9 - What is refused, what is warned, and the Docs of release 0.1.0

Before any call to Google, exit 3 naming the line: U+0000 and a control character below U+0020 other than tab, LF
and CR (TX-008, CB-309 raw). Warned at `init`: U+E907, a lone CR in code, a file of more than 10,000 paragraphs.

**Take-over.** Release B keeps every path of release A in the file, frozen, for a state file of rules 1: those
are 0.1.0's paths with A's fixes. Such a file is synced by those paths until a run ends in sync on both sides; that
run then makes one
announced whole replace from the file as written and the state becomes rules 2. So a changed Doc is pulled by the
frozen paths first, by the release the user has. A file under `edits_only` is never replaced without being asked:
it stays on the frozen paths until a run given `--replace`. The frozen paths go in the release after B, and
there a state file still of rules 1 is exit 3 at every command, naming the two ways on: a run given `--replace`,
or release B. Its limit
is 0.1.0's own: 0.1.0 reads 399 of the recorded Doc edits as in sync, 359 of them with an unchanged export, and
the others a page or section break, which the replace removes.

### The config file

- **One file** for every synced file (PLR-20261207-03): `config.yaml` in the config directory, as `config_dir()`
  finds it. It lists every option with its default, and each other value as a commented-out line under it. A
  config file beside each markdown file is the rejected option.
- **Per file**: `footer`, `edits_only` and any other option set for one file are keys of its state file. **A flag
  is of its run alone, but at `init`, which writes it as the file's key**, as `--no-footer` and `--edits-only` do
  today. Later the key is written by the flag with `--save`, `--tick replace --save`, and removed by
  `--tick default --save`, so the config file rules again. `--save` is new and is this record's proposal.
- **Precedence**: a flag of this run; the environment (`$MD2GDOC_ACCOUNT`); the state file; `config.yaml`; the
  built-in default.
- **Who writes it**: the tool, complete, at the first command that finds none and may write; a dry run and
  `status` write nothing. An upgrade appends new options and touches no other line.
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
| `tick` | `literal`, `replace` | `literal` | new; today a whole replace |
| `new_block` | `literal`, `replace` | `literal` | new; today a code run or a whole replace |
| `footnote`, `image` | `requests`, `replace` | `requests` | new; today a whole replace |
| `read_gap` | seconds, 2 or more | `2` | new, R1 |

The count of tries is no option: R1's way out needs all five.

### The build order

Only one cut gives every release a whole read path and a whole write path: the reader, the carry and the writer
ship together, because the carry needs the Doc in the form Google gives the file as written, and 0.1.0's edit
path cannot push to a Doc in that form.

1. **Release A**: R1, R8, R7's marker rule, and one change that is no rule of this record: 0.1.0's `normalize()`
   is given the stored `local` in place of the file as it is now, which ends cause 2. The state stays rules 1;
   every path is 0.1.0's.
2. **The write-side pilot**, then this record's R6 and task-list section written again from its answers.
3. **Release B**: the reader, R2, R4, R5 and R7 ported from the simulation and proven by it; then the writer of
   R6, the config file and take-over, beside the frozen paths of 0.1.0.

| Fault of 0.1.0 | Release A | Release B |
| --- | --- | --- |
| Acts on a one-off read, 115 | better: all rejected | same as A |
| Conflict after an edit of the file alone, 64 | better: 62 gone | same as A |
| Footer taken from body; markers refused for good | better | same as A |
| Second sync not quiet after exit 0, 129; whole replace after a Doc edit, 104 | same | better, by R2 |
| A Doc edit written into the file | same | 0 wrong of 2,468; 40 conflicts and 145 stops where 0.1.0 wrote a line |
| A push replaces the whole Doc | same | unproven until the pilot |
| A tick made in the file | same | worse by default for a reader of the Doc, as said under R6 |

### What proves each rule

| Rule | Proven now, with no network | Not proven; where it will be |
| --- | --- | --- |
| R1 | Every stored pair accepted, every one-off rejected | A gap under 2 seconds; other code fonts |
| R2 | An unwritten Doc reads the same at the second sync | The read after a write: pilot rows 1 to 6 and 9; the state that stays: row 8 |
| R3 | The pairing table | The whole simulation with the tool's reader |
| R4, R5 | The measured properties; the plants; two edits together | Two edits on one unit over two syncs, which no export can be put together for (5,074 pairs): pilot row 7. A person's own Enter, hand steps H1 to H8 |
| R6 | Nothing | The pilot, then each kind written and read |
| R7 | Part 4, on 10 cases a scenario: the carry and `merge3()` as they are. Its two additions have no code in the simulation | The same live, on every full case; the two additions |
| R8 | The second clause on every file | The first clause: the record masks ids. The footer write by the id's shape |
| R9 | Nothing: take-over asks 0.1.0's own functions, which proves nothing | A take-over live on a copy of a 0.1.0 Doc with comments |
| Config | Nothing | A file written, read back, and read by a script lacking a key |

Also unproven: an added unit with a style or a link, which the record lacks; a file group (FG-001 holds none); the
check on the tool's own reader. The judge allows a difference the file already had from the last export only as
the very same difference, and that allowance is its weakest point.

### By feature

"Comes back" is Google alone on the file as written. How many Doc edits are carried, by feature, is in the
results file.

| Feature | Comes back from Google as | Only the file holds |
| --- | --- | --- |
| Code block | A code block, lines byte for byte; a fence in a list or quote moved to the margin (CB-001, CB-018 raw) | Fence, indent, info string |
| Paragraph | One paragraph, lines joined by a space (PA-001 raw) | Wraps, blank lines, CRLF, byte order mark |
| Heading | ATX, text in bold (HD-001 raw) | Setext, closing hashes, its own bold |
| Emphasis, strikethrough, code span | `**`, `*`, `~~`, the span (EM-001 raw) | `_`, one `~`, backtick count |
| Link | An inline link; a relative target gets `http://` (LK-573 raw) | The spelling, a label, a title |
| Image | A `data:` address (IM-001 raw) | The address |
| List, task list | Items, numbers counted again; `[-]` as `[ ]` (LI-001, TL-003 raw) | Marker, numbers, `-` |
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

1. **A tick made in the file**: `literal` stands as decided; the maintainer keeps or turns it after the pilot.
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
  codes stay.
- A Doc edit the tool cannot place is a conflict on its units where today it is a line written in the Doc's
  shape: 1.7% of ordinary edits, measured.
- [tests/roundtrip/design/](../../tests/roundtrip/design/) stays in the tree as the reference; step 3 keeps its
  numbers.
- [chadkit/language.md](../language.md) needs rows for settled read, unit, token, stretch, stop, file-only part,
  the check, take-over and config file, and new meanings for whole replace, literal form, state file, rules
  number and snapshot.
