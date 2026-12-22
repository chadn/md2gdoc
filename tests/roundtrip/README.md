# The round-trip record

What Google Docs and md2gdoc really do with markdown on the way to a Doc, under an edit, and on the way back, written
down by live runs and kept as files the tests replay with no network. Made for PT-066, step 1 of the plan in
[chadkit/work/PT-066.md](../../chadkit/work/PT-066.md). The record holds what was observed, never what should
happen; nothing in it is marked right or wrong.

- [cases.py](cases.py): the cases as Python data, so that no editor touches a trailing space or a tab: the markdown,
  the edits, the tiers, the samples, the hand steps, the table of features (`FEATURES`) and what no case holds
  (`HOLES`, `SECTION_HOLES`, `ROW_HOLES`).
- [record.py](record.py): the live recorder and the offline replay; [report.py](report.py) writes the block below.
- [hand.py](hand.py): the edits a person makes in the Docs editor. It is no part of the frozen recorder, and its
  steps supersede the hand steps of [cases.py](cases.py).
- [store.py](store.py): the form a case's record takes on disk, each repeated value kept once.
- [record/](record/): one JSON file a case, written by the recorder only, with
  [record/\_status.json](record/_status.json) (the runs and the counts),
  [record/\_coverage.json](record/_coverage.json) and [record/\_shared.json](record/_shared.json) (the values two
  or more case files hold), and [record/\_combined.json](record/_combined.json), the combined run.
- [tests/test_roundtrip.py](../test_roundtrip.py): the offline checks.

## Tiers: how much is tried on a case

Chad allowed about 1,000 Docs for this step, and the Docs API takes about 60 writes a minute, so not every case
gets every edit. A case says its tier and why (`tier`, `why`); `TIERS` in [cases.py](cases.py) has the wording.

| Tier | What is run | What it does not show |
| --- | --- | --- |
| FULL | Every standard edit on both layers (D01 to D22, F01 to F15), the further ones that have a place in the case, the footer-on part | The edits on the prose paragraph and at the Doc's end outside the cases of `WIDE`; an edit on both sides outside `BOTH_SIDES`; `pull` and `push` alone outside `FRESH`; edits with the footer on outside `FOOTER_SAMPLE` |
| CORE | The import; `init` and `sync` again, plain and with the footer on; four Doc edits (change a word, add a line, delete a line, bold) and two file edits (change a word, add a line); for a task list the edits of a box | A split, a join, an edit at the start or the end, any edit of the prose around the unit, any edit with the footer on |
| IMPORT | The import and its export; `init` and `sync` again, plain and with the footer on | Any edit |

A case of the raw layer alone (`layers`) creates no Doc and says nothing of md2gdoc. A CORE case with no unit to
edit takes its six edits on the prose (`CORE_DOC_PROSE`, `CORE_FILE_PROSE`). The cases numbered 501 to 592 are
the additions a review of the case list made, each with its number in the id.

## Layers, scenarios, runs

- **raw**: Google alone. The case's bytes go to a reused Doc by `files.update`, the `text/markdown` export is read,
  and each Doc edit is made by the Docs API (`batchUpdate`) on a new import of the same bytes. No text function of
  [md2gdoc.py](../../md2gdoc.py) runs. `raw_create` holds the import alone through `files.create`, for the cases
  of `CREATE_SAMPLE`.
- **tool**: md2gdoc as a user runs it, `md2gdoc.main(argv)` in a temporary folder: `init --no-footer`, `sync` again,
  then each Doc edit and each file edit followed by a command, every call to Google kept with its answer.
  `tool_footer` is the same with the footer on, under The footer.

A scenario is one thing tried from a known state: the import, `sync` again, one edit. After an edit on the tool
layer comes the command, `sync` unless the edit names another (`command`: D70 is a Doc edit then `pull`, F70 a file
edit then `push`), and then on every tier a second `sync` (`sync_second`): whether it said `in sync`
(`reports_in_sync`) and whether the file, the state and the export are as the first command left them
(`after_equals_before`), each stored again only where it changed. For F61 to F66 a Doc edit is made before the
file edit (`with_doc`; its result is `doc_edit`), so one `sync` meets both; F62 then takes the conflict markers out
of the file, the file's side kept, and runs `sync` (`resolved`) before the second `sync`.

On the tool layer `init` creates one Doc in each of a case's two runs, and every scenario but the run's first starts
from a **reset**: the Doc is given again every write `init` made, the file and the state file are put back byte for
byte, and the export is read until two reads agree and equal the export read after `init` (`before_equals_init`,
and `before` when the `documents.get` was then another). Whether a reset Doc behaves as a new one is measured: one
scenario of each run comes right after `init` (`first_keys()`, `agreement.first_after_init`), and `run --fresh`
runs one scenario of each case of `FRESH_SAMPLE`, plain and with the footer on, each on a Doc `init` has just
created by a real `files.create`, and compares it with the recorded result (`tool_fresh`).

Every scenario is run twice, the raw layer on one reused Doc, the tool layer on two Docs. Its result is written only
when two runs agree byte for byte, keys that open with an underscore aside. When they disagree it is run up to 3
more times until two agree. **That is a selection**: `agreement.runs_of_the_others` lists each scenario that took
more than two runs, and every run that gave something else is an event. A scenario no two of five runs agree on is
left out of `observed` and named in `agreement.unstable`. The two `init` runs must agree too; when they do not a
third Doc is created and the odd one is an event.

## Events

`events` in a case's file holds what one run saw and the result does not show, each with `at`, `recorder`, `layer`,
`scenario`, `run`, `kind`, `cause`, `sent`, `saw` (the whole run, for a run that differs), `did`, `places`, `acted`.

| `kind` | What happened |
| --- | --- |
| `run_differs` | A run of a scenario gave another result than the two that agreed |
| `no_two_runs_agree` | Each run of a scenario that stayed unstable |
| `error_in_command` | md2gdoc met a 429, a 5xx, a rate limit or no answer inside a command; the scenario ran again |
| `transient_read` | A read of the export by the recorder, while it settled, that was not the settled one |
| `rests_on_unsettled_read` | A run in which md2gdoc read an export that was not a settled one; the scenario ran again |
| `reset_differs` | After a reset the export was the one after `init` and the `documents.get` was not |

`cause` is a text fixed by the event's `kind` for 38 of this recording's 39 events, whatever the run held: for the 19
of kind `transient_read` it is `Google's answer: an export read while the Doc settled`; for the 14 of kind
`rests_on_unsettled_read` it is one sentence that opens `Google's answer: the last export md2gdoc read`; for the 5 of
kind `error_in_command` it is `Google's answer:` and the kind of the error md2gdoc met (3 `TimeoutError`, 2 `HTTP
500`). So `Google's answer` in those is the recorder's name for the kind, not something a comparison found. Only for
the one `run_differs` (FT-562) is `cause` decided from both runs compared (`cause_of()`): `Google's answer` only where
the first thing that differs is something Google sent; `not known` where md2gdoc sent something else after the same
answers or either run did not end as a command ends. `acted` lists what md2gdoc did in that run and the result does
not show (`acted()`); the index below lists every event with a non-empty `acted`. `earlier_events` holds the events of
the recordings before this one, moved there by `begin`. No event is removed; the status file holds a digest of each
case's two lists (`events_sha256`), written as the case ends.

## Retries, settling, and what stops a run

Inside an md2gdoc command the recorder tries no call again: an error goes to md2gdoc as its own `Drive` would give
it and is an `error_in_command` event. The recorder's own calls are tried again up to 7 times (`_tries`,
`_settle.tried_again`): a 429, a 5xx, a rate limit, and an answer cut short or a connection lost
(`http.client.HTTPException`, the socket's and TLS's errors).

After a write the recorder reads the export every 2 seconds: after an edit with a `check` text, until two reads
agree and show it; after a reset, until two agree and equal the export after `init`; after a raw import, until two
agree and are not the export read before it; otherwise **three equal reads, which prove nothing about the write
being in them**. Each read that was not the settled one is a `transient_read` event.

`tool_reads_equal_settled` says of a stored result that every export md2gdoc read in its commands was a settled
one: a read before the command's first write is held to the export that had settled before the command, a read
after its last write to the one that settled after it, and a read between two writes to nothing
(`reads_settled()`). A run where that is false is no result: it is an event, and the scenario is run again.

- A recorder process records one case and ends; the parent writes the status file as each case ends, and every file
  is written whole or not at all. A process that ends early has its case handed out once more, then the case is
  left unfinished and named (`faulted`).
- An exception of the recorder's own inside a call md2gdoc makes is `RecorderFault` (exit code 5): every process is
  stopped and the recording is void: fix, then `begin` again.
- SIGTERM, SIGHUP, a token Google will not refresh, and the limit of Docs are a stop (exit code 6): what is
  finished is kept, and `run` started again records only what is not (`--again` records a finished case again).

## The footer

The plain tool layer runs with `--no-footer` because with the footer on what md2gdoc sends depends on the Doc's id:
the footer's third line is the Doc's link, and an id with a `_` next to a `-` makes that a line the edit path does
not write, so the push is a whole replace (a test shows it with made-up ids). `tool_footer` holds, for each of the
case's two Docs, `init` with the footer on and `sync` again, for every case of the tool layer, and for the cases of
`FOOTER_SAMPLE` every edit, with four edits of its own: D80 and F80 inside the footer, D81 and F81 under it. The
two runs need not agree; both are kept with `id_shape`, the id with every letter and digit as `0`. `differ` says
whether they differed once the id's mask is out of both; a scenario they differ on is run again on each Doc until
two runs on it agree (`runs_again`). One that never does is left out and named in `no_two_runs_agreed`.

This `init` creates no Doc: its `files.create` is answered by `files.update` on the run's Doc (`_answered_by`); the
fresh sample compares that with a real `files.create`. The part runs by a clock of the recorder's, `CLOCK`, `init`
at `0000-00-00 00:00am ZZZ` and every later command at `0000-00-00 00:01am ZZZ`, the second and the third command
of a scenario alike, because md2gdoc's edit path rewrites only the digits of the time that changed. So the record
holds a footer whose time moved once after `init` and none whose time moved between two later commands.

## The edits

An edit's `kind` says what is done and how; `target` says where: the case's unit (`code`, `heading`, `list item`,
`table cell` ...), `prose`, `document`, `mark`, `footer`, `structure`. On the raw layer a code block's lines are
paragraphs; on the tool layer a block md2gdoc sent is one paragraph, a code run, whose lines end in U+000B, so an
edit that adds or splits a line names what it inserts (`by`). With the anchor `nth` a case's unit edits are made
at that occurrence of the needle.

The edits are data in [cases.py](cases.py) (`doc_edits`, `more_doc_edits`, `file_edits`, `more_file_edits`,
`box_edits`), and the last table below lists each by id, kind and target with what became of it. D01 to D22 and
F01 to F15 are the standard ones: text put in, taken out, split, joined or made bold, in the unit and in the prose.
D23 and D44 delete the block and the whole body; D25 to D35 set a style or a paragraph's kind; D36 to D43 insert
structure (table rows, a table, an image, a footnote, breaks); F21 to F44 change markup in the file (a fence, a
task box, a heading, a list, lines moved, everything deleted, spaces alone); F61 to F66 are an edit on both sides
before one `sync`; D70 and F70 are a word changed, then `pull` or `push` alone; D80, D81, F80 and F81 are the
footer's.

`landed` says where an edit landed. For a Doc edit: the paragraphs that differ before and after it (`at`, `before`,
`after`); `text_is_the_request_applied`, whether the text after is exactly the requests applied to the text before
(null for a request that is no text: a style, a table, a break); `rest_equals_before`, whether every other element
of the body is as before. For a file edit: the lines that differ. An edit whose needle the Doc or the file lacks
is stored as `not_applicable` with the reason; one Google refused, with its `error`.

A refusal is not always Google's answer to the kind of edit: it may be the answer to the range the recorder sent. The
recorder deletes a line (`scope` `line`) from the start of the line's paragraph. A native code block opens with one
mark U+E907 and closes with another, and its first line's paragraph opens with the first of the two, so on a block's
first line the range takes in one of the block's two marks; on the last line of the body or of a table cell it takes
in the segment's last newline. So D05, `delete a code line and the break that ends it`, refused in CB-001 (the range
is 25 to 36, the first mark is at 25) says that the recorder asked for one mark to be deleted. It does not say that
Google will not delete a code line: where the line is not the block's first the same edit is applied (CB-013, CB-135).
Of the raw layer's 163 refusals of D05, 151 have one mark in the range and 12 the segment's last newline (HD-560,
HT-528, LK-559 among them); none is of another kind.

What the record shows of each class of range, and no more than that; no rule of the Docs API is claimed here, and the
block below has the counts by edit and layer:

- One of a block's two marks in the range: refused every time (D05 151 on the raw layer and 49 on the tool layer, and
  one Doc edit before a file edit), with HTTP 400 and `Invalid deletion range. Cannot delete the requested range.` No
  edit sent such a range and was applied.
- Both marks of a block in the range: applied, in D23 (33 raw, 13 tool) and D44 (37 raw, 14 tool), but for two. The
  raw D23 of CB-024 and of CB-391 was refused with the same message as above, and the record does not say why: in both
  cases a second block follows the first with no paragraph between them in the Doc, and the range holds both marks of
  the first block and none of the second. These two are unexplained.
- A segment's last newline in the range: refused in D05, D07, D18 and D20 and in 3 of the Doc edits made before the
  file edit F64, with that message or with `The range cannot include the newline character at the end of the
  segment.`, and applied in D44, `delete everything in the body`, where the range takes in the last newline of a table
  cell together with the whole table (TB-001, TB-558: on the raw layer, the tool layer and both footer-on runs of
  TB-001).
- None of the three: applied, but for one D07 (CB-017). An insertion Google refused is D15, text put right before a
  block's first mark.

Each refusal of the second and the fourth kind is named in the block with the case and Google's words. What Google
does with a block's first line deleted by a range that leaves the mark alone is in no case.

## Edits by hand

What the Docs API cannot stand for is tried by a person, with [hand.py](hand.py) and nothing else: the recorder's
`hand` command and `HAND_STEPS` in [cases.py](cases.py) are frozen with the recorder and superseded, because several of
those steps cannot be run as written. They ask for a note the command has no argument for (H10, H20, H22), for the
file and the Doc after the command has trashed them (H20, H22, H24), for `sync --footer`, which md2gdoc does not
have (H24), for a second run that nothing tells from the first (eight steps), and for chips and pastes that put a
real name in the export (H11, H12). `STEPS` in [hand.py](hand.py) holds H1 to H30 again with the same `kind`,
`api` and case:

- A step done more than once is a list of runs with their own instructions: `--run N`, stored as `run` and
  `of_runs`; a run stored a second time holds `again`. 46 runs in all.
- `--note TEXT` is stored with the entry, and a question a step asks is asked at the terminal and its answer stored.
  SIGTERM and SIGHUP end a run as Ctrl-C does: nothing is stored and the run's Doc is trashed.
- The file and the Doc are kept until the step's last command. H20 goes on after the first `sync` with an undo in
  the Doc and a second `sync`; H22 with a change to the file, a `sync` and a question; H29, an edit in the Doc while
  `sync` runs, is run by the command too: it changes the file and starts `sync` six seconds after Enter.
- H24's footer comes from `init` without `--no-footer`, and its four edits of the footer are four runs.
- H7, H13, H25 and H26 leave something outside the Doc's body (a pending suggestion, a header, a second tab, a
  restored version), so each run gets a Doc of its own, trashed after it; the other raw-layer runs share the one
  reused hand Doc. H20, H22, H24 and H29 are of the tool layer alone, where `init` creates the Doc.
- No real name reaches the tree: H11 pastes from two files the command writes, H12 keeps the link chip, the date
  chip and the dropdown and drops the person chip and the file chip (`DROPPED`), an entry that holds a person chip,
  an address or a chip of a link outside example.com is not stored (the note is read for addresses too), and every
  word of the entry's exports, files, note and answers that the step did not ask for is shown to the person, who
  must type `yes` before the entry is stored. Text that is in the Doc and in no export, a second tab's or a
  header's, is not shown.
- Each entry carries the SHA-256 of [hand.py](hand.py) beside the recorder's stamp. After an entry is stored the
  command packs the record again and writes the block below again, so a run changes every case file's pointers and
  the status file; `--no-repack` leaves that to later commands.
- Each run prints the Docs counted and left. Every run of every step, each on its own layer, creates 13 Docs: 7 by
  `init`, 5 Docs of their own, 1 reused hand Doc. 48 were left of the 990 when this recording ended.

The first ten minutes, 16 runs: H1 autocorrect (quotes, `...`, `1/2`, `(c)`, `--`), H2 Shift+Enter in a code line, H3
a paste of several lines into code, H4 bold by the toolbar on a word of code, H5 Insert, Building blocks, Code block,
H6 Enter at the end of a block's last line, H7 a suggestion left pending, H18 keys in a code run (six runs, one key
each so that a stored difference is one edit's: Enter inside a line; Backspace at the start of a line; Tab at the
start of a line; text typed before its first and after its last character; the whole code deleted; deleted from the
middle of its first line to the middle of its last), all on CB-001; H8 a checkbox ticked and one unticked (TL-001);
H19 the native code block's language menu and typing in it, then the block deleted as a whole (CB-018, two runs). How
the editor lets a person delete a whole block was not checked when H19 was written: its second run says so and asks
for the way used in `--note`.

The rest, each a few minutes: H9 keys in a list (LI-001), H10 markdown typed with detection on and off, H11 a paste
of rich text, H12 chips, H13 the Insert menu, H14 a table by the menu, H15 images and drawings, H16 the style menu,
H17 the toolbar beyond bold, H20 a block moved and an undo after a sync, H21 Replace all, H22 comments and
suggestions of each kind, H23 autocorrect at more places, H24 the footer by hand, H25 a second tab, H26 select all
and delete, undo, a version restored, H27 a list changed by the menu, H28 links by Cmd+K, H29 an edit in the Doc
while `sync` runs, H30 characters by the keyboard and the picker. H2, H3, H4 and H6 name `alpha`, `gamma = 3` and
`Para after the block.`, so a second run of them fits a case that holds those in another kind of code: `--case
CB-018` (a fence inside a list item, a native block) or `--case CB-007` (a four-space indented block).

One is recorded, H8 on TL-001: `hand` is empty in every other case file.
`dry` takes every run from its first line to a stored
entry with the record's own answers in place of a Doc and a person, in a temporary folder; that shows the command
runs, and nothing about what a hand edit does. The path that talks to Google and to a person has run once, for H8
on 2026-12-07: the entry was stored, and the packing after it prints nothing for some minutes and was stopped by
hand, then finished with the `repack` command of [record.py](record.py). No other step has run live.

## Running the recorder

It writes to Google with the default md2gdoc profile. One recorder command runs at a time, by a lock in md2gdoc's
config directory, where `roundtrip/pool.json` keeps the ids of the reused Docs and `roundtrip/docs-step-1b.json`
the count of Docs created, which stops every run at 990.

`run`, `drift`, `combined` and `hand` here, `run` of [hand.py](hand.py) and `run`, `token`, `leftover` and `sweep` of
[pilot.py](pilot.py) are each given `--calls CAP` (PT-080): the cap on one running total of calls to Google that the
three files share and keep across runs, in `roundtrip/calls-recorder.json` beside the count of gdocs, which every
process of `--jobs` counts in too. Every try of every call these commands make through the recorder's `Live.call` is
counted before it is sent, md2gdoc's own calls in a tool-layer command among them: the call that would pass the cap is
not sent and the run stops, keeping back a call for each gdoc made and not trashed, counted from the moment its create
is counted, and three more, which [live.py](live.py)'s ledger keeps for a listing by name at the end. The cap is stored
at the ledger's first use and `--calls` only raises it, at the command's first call, so a command its own checks refuse
leaves it as it was and a run stopped and started again goes on from its count; a line says each cap set or raised, old
and new, and a `--calls` below the stored cap, which holds. The `files.create` of `init` answered by `files.update` on a
reused gdoc counts 2, for the two requests it sends.

Not counted: the OAuth token's refresh, which md2gdoc's `connect` and the Google client libraries make below any call of
the recorder's; a request the client libraries send again below one try; `token` of [record.py](record.py), which
refreshes the token alone, with no ledger; and [live.py](live.py), whose calls count in the ledger its own `--ledger
PATH` names.

```text
uv run --script tests/roundtrip/record.py token
python3 tests/roundtrip/record.py begin --why "..." [--scope ID ...]
uv run --script tests/roundtrip/record.py run --calls CAP [--only ID ...] [--layer raw|tool|both] [--jobs J] [--again]
uv run --script tests/roundtrip/record.py run --calls CAP --route create
uv run --script tests/roundtrip/record.py combined --calls CAP
uv run --script tests/roundtrip/record.py run --calls CAP --fresh
uv run --script tests/roundtrip/record.py drift --calls CAP --sample N [--seed S] [--layer ...] [--jobs J]
python3 tests/roundtrip/record.py repack | coverage | status | recount
python3 tests/roundtrip/report.py readme [--check]
python3 tests/roundtrip/record.py list | events [--only ID ...] | show ID [PATH]
python3 tests/roundtrip/hand.py list | dry [STEP ...]
uv run --script tests/roundtrip/hand.py run STEP --calls CAP [--run R] [--case ID] [--layer raw|tool] [--note "..."]
caffeinate -i nohup uv run --script tests/roundtrip/record.py run --calls CAP --jobs 6 > LOG 2>&1
pgrep -f 'bin/python3 .*record.py'
```

A recording is `begin`, then the commands after it with [record.py](record.py), [cases.py](cases.py) and
[store.py](store.py) unchanged throughout: each section carries the SHA-256 of the three, and a test fails when the
three files in the tree do not hash to it. On 2026-12-22 [record.py](record.py) was changed after the recording,
for the cap on calls (PT-080): the test takes the stamp of the recording while the file hashes to what that change
left, and shows by its syntax tree that only the parts the cap needs differ from the file that made the record. That
comparison reads the file that made the record from commit 7d7c163, and is skipped where the commit is absent, a
clone of `main` after the squash merge or a shallow one: there the pinned hash alone holds. Since that change `begin`
must come before the recorder runs again.

- `token` asks Google for a new access token and writes nothing. The OAuth app is in Testing status, where a
  refresh token lasts seven days: run it before `begin`.
- Run the long command under `caffeinate` and `nohup`, as the block's last lines have it, and read the log for
  `ended early`, `fault`, `stopped` and `unfinished`. Before starting it again, the `pgrep` must print nothing.
- `begin --scope` with `MD2GDOC_ROUNDTRIP_RECORD` set to another folder is a smoke run, its record out of the tree.
- `combined` sends the raw-layer cases in texts of at most 40 cases and says for each case whether its part of the
  export equals the export it gave alone, blank lines at the ends aside. It ends at the first text it cannot
  import, so its scope must leave out a case that has no import.
- `drift` runs a sample again, once, and prints every place that moved; it changes no result and reads no event.
- `recount` counts the gdocs alive in the ledger of calls again from the lists of gdocs not trashed the pool keeps,
  [pilot.py](pilot.py)'s and [live.py](live.py)'s, with no call to Google, and prints the count before and after. Run
  it, with no recorder running, after a process was killed or a gdoc was trashed another way, where a run stops with
  more calls kept back than gdocs left to trash.
- The others call nothing at Google. `show CB-001 tool/observed/doc_edits/D01` prints a part with every pointer
  followed. `repack` moves what two case files hold into the shared file.

## A case file

`id`, `feature`, `title`, `tier`, `why`, `covers`, `input`, `account` (a personal Google account, the only kind
tried), `events`, `earlier_events`, the sections, `hand` and `store`. A stored text is `{"text": ..., "odd":
[...]}`: the string in ASCII JSON, so a tab is `\t`, and its odd characters by name and line. A section has
`route`, `md2gdoc` (the commit, and whether [md2gdoc.py](../../md2gdoc.py) differed from it), `recorder`,
`input_sha256` (what [cases.py](cases.py) gave it; a test fails when that changed), `runs`, `digest` and
`agreement`, and `observed`:

| Field | Meaning |
| --- | --- |
| raw `import` | The first import: `export`, `documents.get`, `route` |
| raw `edits.<id>` | `edit`; `before_equals_import`, `before`; `used`, `requests`; `error` when Google refused; `not_applicable` when no needle is in the Doc; `after`, the export and Doc; `landed`; `route` |
| tool `init` | The command, `file_after`, `state`, `export_after`, `documents.get` |
| tool `sync_again` | The command, `reports_in_sync`, `file_changed`, `file_after`, `state_after` |
| tool `doc_edits.<id>` | As a raw edit, with `export_after_edit` and `documents.get_after_edit`; then the command |
| tool `file_edits.<id>` | `doc_edit` where a Doc edit is made first; `file_before_sync`, `landed`; then the command |
| tool, both | `sync`, the command; `file_after`, `state_after`, `export_after`, `documents.get` after it; `resolved`; `sync_second`; `tool_reads_equal_settled`; `route`, every write the Doc took |

`tool_footer` has `sample`, `clock`, `runs[]` (`run`, `id_shape`, times, `observed`), `differ`, `differences`,
`runs_again`, `no_two_runs_agreed`; `tool_fresh.observed.<scenario>` has `compared`, `equals_the_reset_result` and
`differences`. A command is `argv`, `exit`, `stdout`, `stderr`, `route`, `wrote`, `crash` when md2gdoc raised
anything but a message or a Google error, and `traffic`, each call to `Drive` with its input and answer. A key
that opens with an underscore is left out of the digest.

Masked, so that two runs agree and no id reaches the repository: a document id is zeros of its length (with the
footer on keeping each `_` and `-`), the footer's time is the clock's, and revision, heading, list and object ids,
names, emails, Drive versions, an image's `data:` address and the temporary, repository and home folders are words.
From each `documents.get` the title and the styles are dropped (`dropped_styles_sha256`). On disk
([store.py](store.py)) a value of 32 characters or more held more than once is kept once, in the file's `store`
(`$`) or, when two files hold it, in the shared file (`~`).

## What the offline tests prove, and what only a live run does

`ReplayDrive` stands where md2gdoc's `Drive` stands and answers each call with the recorded answer, in order, only
when the input is the recorded input byte for byte. The tests run the recorded commands again this way. Two kinds
of check follow, and they are not worth the same.

The tool layer is release 0.1.0's: md2gdoc as recorded. Release A of
[PD-005](../../chadkit/decisions/PD-005-one-reader-paired-texts.md) reads the Doc more often than 0.1.0 did, so the
replays run against `SettledDrive` in [tests/test_roundtrip.py](../test_roundtrip.py), a `ReplayDrive` that answers
writes as above and answers each read from the reads the record holds of the same state of the Doc; its docstring
says all it assumes. Of the 14,341 recorded commands, release A changes 247 on purpose, told from the record by
`changed_on_purpose()` and asserted one by one in [tests/test_release_a.py](../test_release_a.py): 130 by the
footer's rule (`footer`), 84 by reading the Doc with the fences of the last sync (`cure`), 18 by the marker rule
(`markers`), 12 second syncs that are now in sync (`unchanged`) and 3 syncs of a fence's language alone that no
longer write the Doc (`held`). Every other command gives the recorded result byte for byte.

Computed again by the recorder's own functions from other stored data. A byte changed in one place fails these even
when every digest was changed with it, but a fault in a function fails nothing, since the function made both sides:

- Each command's `exit`, `stdout`, `stderr`, the file after it and `state_after`, from its `traffic`; the commands of
  `resolved` and `sync_second` too, each from the file and the state the one before it left. By default this is done
  for every FULL case, for every case with a tool layer that this file names outside the block or that the section on
  step 1b of the task's work file names, read as the tests run (`pinned()`: 16 cases beyond the FULL ones), and for a
  seeded sample of 6 of the other cases that have a tool layer: 101 of the 425. Every other case with a tool layer
  is replayed by `Same` in [tests/test_release_a.py](../test_release_a.py), with the same fake and the same checks,
  so the default run replays every recorded command once; `SettledRead` puts a one-off read in place of an export for
  one in three of each kind by default, and for all with `MD2GDOC_ROUNDTRIP_ALL=1`. Run the
  tests with `MD2GDOC_ROUNDTRIP_ALL=1` whenever [md2gdoc.py](../../md2gdoc.py) or the record changes; the gate's
  script runs the default alone.
- An edit's `requests` and `used`, from the Doc before it; `file_before_sync`, from the file after `init`;
  `landed`, from the Doc before and after.
- `wrote`, `reports_in_sync`, `file_changed`, `tool_reads_equal_settled`, each `route`; the status file's counts and
  `input_sha256`; `docs` from the runs listed; each case's events against `events_sha256`; the three hashed files
  against every section's stamp; every section a case is due; `agreement.first_after_init`; the footer's `differ`
  and `differences`; the `cause` of the one `run_differs` event, and `acted`.

Read from the stored JSON by the tests alone, with no function of the recorder's on either side (the class
`Independent` in [tests/test_roundtrip.py](../test_roundtrip.py)):

- Every Doc edit's requests, classed by the range against the Doc before it, and each class counted as applied and as
  refused; a refusal whose range holds one mark or a last newline has one of the two messages, and every other refusal
  is named in the block below with Google's words; a refused edit left the Doc's text as it was.
- Every word of a file's fenced code is in the case's raw export (3 cases excepted by name, with the reason), and a
  raw export shares at least as many words with its own case's file as with any other's (27 cases excepted, each
  with the case it is nearer to). This catches an export put under another case unless the two files hold the same
  words: CB-001 and CB-002 differ in the fence alone, and their exports swapped pass this check and are caught by
  the next.
- The info string a fence comes back with is the same for the same info string sent, over the 221 cases with one
  fenced block, in the import's export and in the exports after D01 and D10. The table of them in the block is
  computed again.
- The events in the case files are as many as each run counted as it ended (the status file's `runs[].events`),
  the fixed texts of `cause`, and the block's counts of one-off runs from `acted`.
- Why a section did not finish: each such case is named below by hand with the status file's reason.
- D01 changes one word: on each layer the export before it and the export after it have as many lines and differ in
  one (320 cases on the raw layer, 316 on the tool layer). So an import's export, or the export after `init`, changed
  alone in more than one line fails. Each word a Doc edit put in is in the export read after it.

The combined run is checked by `TestRecordFiles.test_the_combined_run`, which is not of that class: it cuts each
of the 545 parts again from the stored export with the recorder's `split_combined()` and holds it against the
export the case gave alone, so it ties two stored texts and rests on that one function for where a part ends.

Faults planted in a copy of the record, each with the digests, the status file and the block below made to agree
again, and whether a test failed. The first five are the ones the review of this recording found uncaught:

| Planted | Default run | What failed |
| --- | --- | --- |
| The raw exports of CB-001 and CB-002 swapped | caught | the info string check, the combined run's parts |
| BQ-002, F01: the `sync` made to end with exit code 3 | not caught | with `MD2GDOC_ROUNDTRIP_ALL=1`, the replay |
| CB-009, F08: the one-off run taken out, with its trace in `agreement` | caught | the events against the runs' counts |
| `py` taken out of the 38 raw exports of CB-001 that hold it | caught | the info string check, the combined run's parts |
| CB-001, D05: the refusal made HTTP 500 `Internal error encountered.`; `why` of TX-581 changed | caught | the class of the range, the reason said by hand |
| CB-013, D05, applied in the record: made a refusal with the Doc as before | caught | `landed` and `route`, by the recorder's own functions |
| The combined run: the part of CB-110 said to equal its export alone | caught | the combined run's parts |
| CB-009: the `cause` of a transient read given as md2gdoc's | caught | the fixed text of `cause` |
| HD-001: the heading in the import's export made level 3 | caught | the combined run's parts |
| CB-001, D05: the refusal given the other message of a refused range | not caught | nothing |

The twelve of the second review, run again on the tests as they are now:

| Planted | Default run | What failed |
| --- | --- | --- |
| CB-135, raw D05: the export after it is the import's, the deleted line still there | caught | `landed`, by the recorder's functions |
| CB-001, raw D12: the U+000B taken out of the export after it | not caught | nothing, with every case either |
| FN-001, raw: the import's export with the footnote where the file has it | caught | one line differs after D01 |
| TB-002, tool: the markdown `init` sent given its alignment row back | caught | the replay; the case is pinned |
| CB-510, tool: `sync` again said to have left the file as it was | caught | the replay; the case is pinned |
| A CORE case outside the default replay, tool: the warning of `init` taken out of its stderr | not caught | with `MD2GDOC_ROUNDTRIP_ALL=1`, the replay |
| The same case, tool: the code spans taken out of the export after `init` | caught | one line differs after D01, and what is read from a command's output |
| CB-001: an earlier one-off run taken out of `earlier_events` | caught | the events' numbering |
| CB-110, raw: its info string, which no other case has, changed in 5 exports | not caught | nothing, with every case either |
| CB-007, tool D01: the export after `sync` changed in spaces alone | caught | what is read from a command's output |
| CB-032, raw D15: the refusal made an edit with no place | caught | the requests made again from the Doc |
| A case outside the default replay, tool F01: stdout said a whole replace | not caught | with `MD2GDOC_ROUNDTRIP_ALL=1`, the replay |

Both tables were run before release A. The three rows caught only with `MD2GDOC_ROUNDTRIP_ALL=1` are of a command
outside the default replay of [tests/test_roundtrip.py](../test_roundtrip.py); the default run now replays such a
command through `Same`, and these faults were not planted again to see it fail.

Still not caught by any offline test, and caught only by `drift` or a new recording, since nothing else stored
says what they should be:

- An export changed in characters that are not part of a word, or in a word outside a fence's code, where md2gdoc
  did not read that export in a command. The import's export on the raw layer is the exception, for the 505 cases
  whose part of the combined run equals it: there a changed byte fails. The exports after an edit have no such
  second copy.
- A `documents.get` in everything but its text and the classes above; an answer in `traffic` md2gdoc does not read.
- The message of a refusal changed to the other message of a refused range; `why` of an unfinished section changed in
  the status file and in the sentence below together.
- A U+000B taken out of the export after an edit that put one in (CB-001, D12): the export holds the U+000B after
  about half of such edits, so no check can ask for it.
- The info string of a case that is the only one with it, changed in every export of the case (CB-110): 53 of the 58
  info strings in the block's table rest on one case each, and for those the record is the one witness.
- A word changed, in a case whose part of the combined run differs from its export alone (HT-010), in the combined
  export and in the stored part together, with the digests and the status file counted again: the part is cut again
  from that same export, and nothing else stored holds it.
- An event changed in its text, with the status file's digest; an event taken out together with the count in the
  run that left it; `_settle`, `_tries`, `_start`; `tool_fresh` where it says a scenario equals the recorded one;
  the Docs a run says it created, changed together with the sums.
- Weak by construction: `not_in`, the check that a Doc's words are in the export, looks for a word anywhere in the
  text, and is one way (the Doc's words in the export, not the export's in the Doc).

The default run of every test of the repository takes about 72 seconds: it replays every recorded command once,
packs again 6 FULL cases and 24 others, runs one hand step dry and puts one in three of the one-off reads in place of
an export. `MD2GDOC_ROUNDTRIP_ALL=1` packs again and runs dry every case and step, replays every case in both test
files and puts in every one-off read, and stores two hand entries in a copy of the record, packs it again and runs
every test on the copy; it takes about ten minutes.

## This recording

Every number and list in the block is written by [report.py](report.py) from the status file, the case files and
the combined run's file, and a test fails when the block is stale. This is recorder 8's recording; the events of
the recordings before it, the pilot's among them, are earlier events here.

Three cases have no import, so the record says nothing of what Google does with them: CB-379 (a fence inside a
footnote), TX-007 (control characters) and TX-581 (an input of 748,894 bytes). For each the raw layer's reason is
`files.update: no answer after 7 tries`, the recorder's last word, with nothing of what Google answered on any
try: the record does not hold that it was an HTTP 500, and no refusal by Google of these texts is recorded. For
CB-379 and TX-007 the tool layer and the footer-on runs did not finish either, with `init: init met HTTP 500`: that
one answer to md2gdoc's `files.create` is an `error_in_command` event in each of the two case files, and the only
HTTP 500 the record holds for them. The case file of TX-581 holds its input and nothing else.

The combined run is in [record/\_combined.json](record/_combined.json). `combined` in the recording's own folder
ended at the text that holds CB-379, so it was run after the recording, by the same frozen recorder, in a record
folder of its own whose scope left the three cases out; the file is that run's, with two fields added by hand,
`scope_left_out` and `made`, that say so. It created no Doc and is in no run of the status file. Of 545 cases, the
part of 505 equals the export the case gave alone, 21 differ and 19 have no part because the case's heading was not
found in the export; the block names each.

Read the one-off runs with this in mind: all 14 of this recording are of kind `rests_on_unsettled_read`, and each
follows a write by the recorder (a reset, and in 5 a Doc edit after it) that the recorder judged settled on two equal
reads. So they show what md2gdoc does with an export that is still moving after two equal reads two seconds apart. And
whether a second `sync` that wrote nothing left the Doc as it was is judged on one read of the export.

Frozen wrong in the hashed files and left so, since a change voids every section's stamp: line 1 of
[store.py](store.py) cites a section of this file that does not exist, and `EXPECTED_REFUSED` in
[cases.py](cases.py) is an expected value in a record that otherwise holds none; nothing in the record or the
tests rests on either. The hand steps of [cases.py](cases.py) are superseded as said above.

The count of Docs kept outside the record is 2 more for this folder (895) than the runs of the status file add up
to (893). The recorder counts a Doc before `files.create` is sent, and the `init` of CB-379 and of TX-007 each got
an HTTP 500 from it, which may be the 2; that is not verified.

<!-- generated from the status file and the case files by the report script's `readme`: start -->

- One recorder state made every section: recorder 8, SHA-256 opening 65c1d3163cbb for [record.py](record.py),
  1c6304e8ac83 for [cases.py](cases.py), 54256cb9bb0a for [store.py](store.py); a test holds the three files in the
  tree to those, [record.py](record.py) since 2026-12-22 to the file PT-080's cap on calls left, its syntax tree
  showing that only the cap's parts differ from the file that made the record.
- 557 cases. By tier: CORE 257, FULL 79, IMPORT 221. Sections: raw 551, raw_create 6, tool 425, tool_footer 425,
  tool_fresh 6. Hand edits: 1.
- Stored results that rest on a read that was not the settled one: none. The recorder runs such a scenario again; a
  test fails on one.
- Sections not finished, so not in the record: 7: CB-379 raw (files.update: no answer after 7 tries), CB-379 tool
  (init: init met HTTP 500), CB-379 tool_footer (init: init met HTTP 500), TX-007 raw (files.update: no answer after 7
  tries), TX-007 tool (init: init met HTTP 500), TX-007 tool_footer (init: init met HTTP 500), TX-581 raw
  (files.update: no answer after 7 tries).
- Scenarios no two runs agreed on, left out of the results: none.
- Scenarios that took more than two runs: 14: CB-009 tool file_edits/F08 (3), CB-009 tool file_edits/F12 (3), CB-010
  tool file_edits/F12 (3), CB-011 tool file_edits/F08 (3), CB-017 tool file_edits/F10 (3), CB-024 tool doc_edits/D09
  (3), CB-105 tool file_edits/F01 (3), CB-105 tool file_edits/F03 (3), FT-562 tool doc_edits/D28 (3), FT-563 tool
  doc_edits/D07 (3), LE-003 tool doc_edits/D03 (3), LK-573 tool doc_edits/D01 (3), LK-573 tool doc_edits/D05 (3),
  TX-580 tool file_edits/F03 (3).
- Imports on the raw layer that never finished, so that the record holds no import of the case: 3: CB-379
  (files.update: no answer after 7 tries), TX-007 (files.update: no answer after 7 tries), TX-581 (files.update: no
  answer after 7 tries). The reason is the recorder's last word on it; what Google answered on each try is not in the
  record. Imports that finished with Google's refusal stored: none. Cases whose `init` ended with an error and is
  stored so: none.
- 323278 calls to Google in 861 minutes of recorder runs; 63 of the recorder's own calls tried again.
- Docs the runs listed in the status file say they created: 894: `run` 865, the fresh samples 12, `drift` 16, the hand
  edits 1. The status file's `this_recording.created` is 882, the runs that are no fresh sample (a hand edit's Doc is
  among them once one is stored), 1.58 a case of 557, the limit 3; 327 by the earlier recordings. The count kept for
  all of step 1b, outside the record, which also holds the smoke runs: 943 of 990; another folder (a smoke run): 47;
  the repository's record: 896.
- Events of this recording: error_in_command 5, rests_on_unsettled_read 14, run_differs 1, transient_read 19. By
  cause: Google's answer 39.
- Events of earlier recordings, kept: 237. recorder 1 13, recorder 2 36, recorder 3 90, recorder 4 34, recorder 5 62,
  recorder 8 2. By cause: Google's answer 136, not known 2, the clock 19, the old recorder's stdout pollution 6, the
  recorder's own fault 74.
- A reset Doc against a new one. First after `init`: 655 compared, 654 agreed at once, differed: LK-573 run B
  doc_edits/D01; 9 were edits with no place and 186 had no run from a reset to compare. Fresh sample: 6 of 6 equal.
  Fresh sample with the footer on: 6 of 6 equal.
- Footer on, the two Docs of a case: 425 cases, differing once the id's mask is out: CB-013, CB-102, CB-108, CB-115,
  CB-213, CB-283, CB-284, CB-292, CS-002, CS-003, CS-005, LI-017, PA-009, PA-547, TH-006.
- `files.create` against `files.update`, the import alone: 6 cases compared; same export and Doc: CB-001, CB-018,
  HD-001, IM-001, LI-003, TB-001; differ: none.
- `drift --layer raw --route update --jobs 6 --seed 1206 --sample 56`: 56 sections of 56 cases compared, 0 places moved.
- `drift --layer tool --route update --jobs 4 --seed 1206 --sample 16`: 32 sections of 16 cases compared, 0 places
  moved.
- The combined run: 545 cases in 30 texts of at most 40 cases. The case's part of the export equals the export it gave
  alone: 505. It differs: 21: CB-110, CB-027, CB-350, CB-377, CB-378, CB-401, LK-008, LK-559, LK-584, IM-001, IM-002,
  IM-004, IM-572, HT-010, HT-587, HT-009, FN-001, FN-002, FN-003, FN-004, FN-005. The case's heading was not found in
  the export, so no part was compared: 19: CB-312, CB-313, CB-314, CB-315, CB-316, CB-136, TX-010, TX-011, TX-523,
  TX-533, TX-534, TX-535, TX-537, TX-565, TX-566, TX-580, TX-583, TX-586, TX-592. Texts whose two runs differ: none.
  Left out, a case that is itself only at a file's start or swallows what follows: FM-001, FM-002, FM-003, FM-004,
  HT-012, TX-009.
  - Not in its scope: CB-379 (no import of it in the record: files.update got no answer in 7 tries, in the main run
    and in a second run); TX-007 (no import of it in the record: files.update got no answer in 7 tries, in the main
    run and in a second run); TX-581 (no import of it in the record: files.update got no answer in 7 tries). Run after
    the main recording by the same frozen recorder, in a record folder of its own whose scope left these cases out,
    the case files of the recording copied into it; `combined` in the recording's own folder ended at the first text
    it could not import, the one that holds CB-379.
- Edits after which the Doc held more or other than the request applied: 5: CB-548 raw edits/D05, FN-001 tool
  doc_edits/D41, FN-001 raw edits/D41, TL-550 tool doc_edits/D05, TL-550 raw edits/D05.
- What became of a deletion by the class of its range, over every edit, the raw layer, the tool layer and both
  footer-on runs of a case. This is a count of what the record holds, not a rule of the API's:
  - Where the range holds one of a block's two marks U+E907: applied 0; refused 201 (D05 200, F64 1).
  - Where the range holds both marks U+E907 of a block: applied 97 (D23 46, D44 51); refused 2 (D23 2).
  - Where the range holds its segment's last newline: applied 6 (D44 6); refused 42 (D05 27, D07 6, D18 3, D20 3, F64
    3).
  - Where the range holds neither: applied 1955 (D01 648, D02 169, D05 421, D07 146, D18 166, D20 160, D23 31, D44
    108, D70 18, D93 4, F61 22, F62 22, F64 18, F65 22); refused 1 (D07 1).
- Edits Google refused where the range holds both marks U+E907 of a block or where the range holds neither, and an
  insertion Google refused: 53, each named here with Google's words:
  - D07 (join a code line to what follows it by deleting the break that ends it), raw, 1, its range holds neither:
    `HTTP 400: Invalid requests[0].deleteContentRange: Invalid deletion range. Cannot delete the requested range.`:
    CB-017.
  - D15 (text right before the block's opening mark U+E907), raw, 36, its range holds neither: `HTTP 400: Invalid
    requests[0].insertText: The insertion index must be inside the bounds of an existing paragraph. You can still
    create new paragraphs by inserting newlines.`: CB-001, CB-002, CB-003, CB-004, CB-005, CB-006, CB-007, CB-008,
    CB-009, CB-010, CB-011, CB-012, CB-013, CB-014, CB-015, CB-016, CB-017, CB-018, CB-019, CB-020, CB-021, CB-022,
    CB-023, CB-024, CB-025, CB-026, CB-027, CB-028, CB-029, CB-030, CB-031, CB-032, CB-391, CB-501, CB-502, CB-507.
  - D15 (text right before the block's opening mark U+E907), tool, 14, its range holds neither: `HTTP 400: Invalid
    requests[0].insertText: The insertion index must be inside the bounds of an existing paragraph. You can still
    create new paragraphs by inserting newlines.`: CB-003, CB-004, CB-005, CB-007, CB-008, CB-018, CB-019, CB-020,
    CB-021, CB-022, CB-027, CB-028, CB-502, CB-507.
  - D23 (delete the whole code block, its marks U+E907 included; a code run, its whole paragraph), raw, 2, its range
    holds both marks U+E907 of a block: `HTTP 400: Invalid requests[0].deleteContentRange: Invalid deletion range.
    Cannot delete the requested range.`: CB-024, CB-391.
- The command after an edit, by exit code, every stored result of the tool layer and of the footer-on runs: exit 0
  5883, exit 2 125.
- The second `sync`, run after every edit's command: in sync, nothing changed 5776, something else 232. On the plain
  tool layer, those that were not `in sync` or changed something, by what they did:
  - exit 2, changed nothing: 79: CB-001 F15, CB-001 F22, CB-001 F41, CB-001 F64, CB-006 F15, CB-006 F22, CB-006 F41,
    CB-009 F15, CB-009 F22, CB-009 F41, CB-010 F15, CB-010 F22, CB-010 F41, CB-011 F15, CB-011 F22, CB-011 F41, CB-012
    F15, CB-012 F22, CB-012 F41, CB-013 F15, CB-013 F22, CB-013 F41, CB-014 F15, CB-014 F22 and 55 more.
  - exit 0, changed the file and the state and the export: 75: CB-003 D06, CB-004 D06, CB-005 D06, CB-007 D01, CB-007
    D06, CB-007 D07, CB-007 D12, CB-007 D14, CB-007 D17, CB-008 D01, CB-008 D06, CB-008 D07, CB-008 D12, CB-008 D14,
    CB-008 D17, CB-018 D01, CB-018 D06, CB-018 D07, CB-018 D12, CB-018 D14, CB-018 D17, CB-018 D70, CB-019 D01, CB-019
    D06 and 51 more.
  - exit 0, changed the file and the state: 52: CB-003 D01, CB-003 D07, CB-003 D12, CB-003 D14, CB-003 D17, CB-004
    D01, CB-004 D07, CB-004 D12, CB-004 D14, CB-004 D17, CB-005 D01, CB-005 D07, CB-005 D12, CB-005 D14, CB-005 D17,
    CB-006 D10, CB-006 D16, CB-006 D18, CB-006 D22, CB-006 D25, CB-006 D26, CB-006 D27, CB-014 D44, CB-015 D16 and 28
    more.
  - exit 1, changed the file: 2: CB-016 D44, CB-021 D44.
- F61, an edit on both sides before one `sync`: exit 0: 22.
- F62, an edit on both sides before one `sync`: exit 2, markers in the file, then exit 0 with the markers out: 22.
- F63, an edit on both sides before one `sync`: exit 0: 22.
- F64, an edit on both sides before one `sync`: exit 2, markers in the file: 18, exit 0: 4.
- F65, an edit on both sides before one `sync`: exit 0: 17, exit 2, markers in the file: 5.
- F66, an edit on both sides before one `sync`: exit 0: 22.
- D70 `pull` alone after an edit: exit 0: 18.
- F70 `push` alone after an edit: exit 0: 18.
- 24046431 bytes in 560 files, 43171 a case.

The recorded cases by feature and tier:

| Feature | Cases | FULL | CORE | IMPORT | Of those, on the raw layer alone |
| --- | --- | --- | --- | --- | --- |
| code block | 319 | 36 | 131 | 152 | 121 |
| line endings | 5 | 3 | 1 | 1 | 1 |
| paragraph | 14 | 2 | 9 | 3 | 0 |
| heading | 17 | 3 | 10 | 4 | 0 |
| emphasis | 10 | 2 | 4 | 4 | 1 |
| strikethrough | 4 | 1 | 2 | 1 | 0 |
| code span | 12 | 2 | 8 | 2 | 0 |
| link | 16 | 2 | 10 | 4 | 0 |
| image | 6 | 1 | 3 | 2 | 0 |
| list | 29 | 5 | 19 | 5 | 0 |
| task list | 10 | 2 | 6 | 2 | 0 |
| block quote | 9 | 1 | 5 | 3 | 0 |
| table | 14 | 2 | 7 | 5 | 0 |
| thematic break | 7 | 1 | 3 | 3 | 0 |
| html | 21 | 4 | 10 | 7 | 0 |
| entities and escapes | 11 | 2 | 7 | 2 | 0 |
| footnote | 5 | 1 | 2 | 2 | 0 |
| alert | 7 | 1 | 4 | 2 | 3 |
| math | 4 | 1 | 2 | 1 | 0 |
| front matter | 4 | 1 | 0 | 3 | 0 |
| footer | 6 | 4 | 2 | 0 | 0 |
| file group | 1 | 0 | 0 | 1 | 0 |
| empty file | 3 | 1 | 0 | 2 | 2 |
| text | 23 | 1 | 12 | 10 | 2 |
| all | 557 | 79 | 257 | 221 | 130 |

Runs in which md2gdoc acted on a wrong or one-off answer: 46, 14 of this recording and 32 of the earlier ones, each a
run whose file, state, exit or way of writing the Doc is not the result's. By what differed, a run counted once for
each: an export read in the command has none of the code's backticks, which the settled export has 42, an export
without the code's backticks was stored as the snapshot 23, the file took a line from an export without the code's
backticks 19, the exit code 15, the last export it read in the command was not the export the Doc settled on 14, the
snapshot 11, the state's local text 9, the file 6, how the Doc was written 5, sent the Doc other content 5, warned
that the Doc holds a different text 5, pulled, nothing to push, where the scenario's result pushes 2. The 30 that left
most behind, of 46; the status file's summary holds all (`in` says which list of the case's file holds the event):

| Case | Event | Layer, scenario, run | Exit | Cause | What md2gdoc did |
| --- | --- | --- | --- | --- | --- |
| CB-009 | `events` 3 | tool, file_edits/F08, A | 3 | Google's answer | exit code 3 where the result has 0; the file it left differs: line 5 is 'alpha \\= 1' where the result has '```python'; the state file's `snapshot` differs: line 1 is 'Para before the block.' where the result has 'STARTLINE here.'; the state file's `local` differs: line 1 is 'Para before the block.' where the result has 'STARTLINE here.'; wrote the Doc by nothing where the result has {'how': 'edits', 'requests': 3}; sent the Doc other content: write 1 of 0 is not the result's, which made 1; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3; the file took a line from an export without the code's backticks |
| CB-010 | `events` 6 | tool, file_edits/F12, A | 3 | Google's answer | exit code 3 where the result has 0; the file it left differs: line 2 is 'alpha \\= 1' where the result has '```python'; the state file's `snapshot` differs: line 1 is 'Para before the block.' where the result has '```python'; the state file's `local` differs: line 1 is 'Para before the block.' where the result has ''; wrote the Doc by nothing where the result has {'how': 'edits', 'requests': 1}; sent the Doc other content: write 1 of 0 is not the result's, which made 1; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3; the file took a line from an export without the code's backticks |
| FT-563 | `events` 3 | tool, doc_edits/D07, B | 0 | Google's answer | the file it left differs: line 6 is '* notes/file.md' where the result has '* `notes/file.md`'; the state file's `snapshot` differs: line 6 is '* notes/file.md' where the result has '* `notes/file.md`'; the state file's `local` differs: line 6 is '* notes/file.md' where the result has '* `notes/file.md`'; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has; pulled, nothing to push, where the scenario's result pushes |
| LE-003 | `events` 1 | tool, doc_edits/D03, B | 0 | Google's answer | the file it left differs: line 3 is 'alpha \\= 1' where the result has '```python'; the state file's `snapshot` differs: line 4 is 'alpha \\= 1' where the result has '```python'; the state file's `local` differs: line 3 is 'alpha \\= 1' where the result has '```python'; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| LK-573 | `events` 1 | tool, doc_edits/D01, B | 0 | Google's answer | the file it left differs: line 4 is '- [beta()](http://docs/beta.md#the-function) in code' where the result has '- [`beta()`](http://docs/beta.md#the-function) in code'; the state file's `snapshot` differs: line 4 is '- [beta()](http://docs/beta.md#the-function) in code' where the result has '- [`beta()`](http://docs/beta.md#the-function) in code'; the state file's `local` differs: line 4 is '- [beta()](http://docs/beta.md#the-function) in code' where the result has '- [`beta()`](http://docs/beta.md#the-function) in code'; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has |
| LK-573 | `events` 2 | tool, doc_edits/D05, A | 0 | Google's answer | the file it left differs: line 3 is '- [beta()](http://docs/beta.md#the-function) in code' where the result has '- [`beta()`](http://docs/beta.md#the-function) in code'; the state file's `snapshot` differs: line 3 is '- [beta()](http://docs/beta.md#the-function) in code' where the result has '- [`beta()`](http://docs/beta.md#the-function) in code'; the state file's `local` differs: line 3 is '- [beta()](http://docs/beta.md#the-function) in code' where the result has '- [`beta()`](http://docs/beta.md#the-function) in code'; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has |
| CB-105 | `events` 2 | tool, file_edits/F03, A | 3 | Google's answer | exit code 3 where the result has 0; the state file's `snapshot` differs: line 5 is '~~~' where the result has 'ADDEDLINE = 9'; the state file's `local` differs: line 5 is '~~~' where the result has 'ADDEDLINE = 9'; wrote the Doc by nothing where the result has {'how': 'a whole replace', 'why': 'structure'}; sent the Doc other content: write 1 of 0 is not the result's, which made 1; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| TB-001 | `events` 1 | tool_footer, B: file_edits/F30, B | 3 | Google's answer | exit code 3 where the result has 0; the state file's `snapshot` differs: line 1 is 'Para before the block.' where the result has '## Para before the block.'; the state file's `local` differs: line 1 is 'Para before the block.' where the result has '## Para before the block.'; wrote the Doc by nothing where the result has {'how': 'a whole replace', 'why': 'structure'}; sent the Doc other content: write 1 of 0 is not the result's, which made 1; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| TX-580 | `events` 1 | tool, file_edits/F03, B | 3 | Google's answer | exit code 3 where the result has 0; the state file's `snapshot` differs: line 1492 is '' where the result has 'ADDEDLINE \\= 9'; the state file's `local` differs: line 1492 is '' where the result has 'ADDEDLINE = 9'; wrote the Doc by nothing where the result has {'how': 'a whole replace', 'why': 'layout'}; sent the Doc other content: write 1 of 0 is not the result's, which made 1; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-009 | `events` 4 | tool, file_edits/F12, A | 0 | Google's answer | the state file's `snapshot` differs: line 1 is '' where the result has '```python'; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot |
| CB-105 | `events` 1 | tool, file_edits/F01, A | 0 | Google's answer | the state file's `snapshot` differs: line 3 is 'CHANGED \\= 1' where the result has '```python'; the last export it read in the command was not the export the Doc settled on; an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; warned that the Doc holds a different text |
| CB-001 | `earlier_events` 2 | tool, file_edits/F03, A and B | [0, 2] | Google's answer | a conflict, exit code 2; an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks |
| CB-001 | `earlier_events` 17 | tool_footer, A: file_edits/F01, A | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-001 | `earlier_events` 18 | tool_footer, B: file_edits/F06, B, again | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-007 | `earlier_events` 14 | tool_footer, B: file_edits/F10, B, again | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3; the file took a line from an export without the code's backticks |
| CB-007 | `earlier_events` 20 | tool_footer, A: file_edits/F01, A | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-009 | `earlier_events` 2 | tool, file_edits/F04, A and B | [0, 3] | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-010 | `earlier_events` 4 | tool, file_edits/F10, A | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-012 | `earlier_events` 9 | tool, file_edits/F10, B | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-023 | `earlier_events` 3 | tool, file_edits/F15, A | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-031 | `earlier_events` 4 | tool, file_edits/F11, A | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-001 | `earlier_events` 8 | tool_footer, B: doc_edits/D13, B | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; the file took a line from an export without the code's backticks |
| CB-001 | `earlier_events` 16 | tool_footer, A: file_edits/F07, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; warned that the Doc holds a different text |
| CB-002 | `earlier_events` 2 | tool, file_edits/F02, A and B | [0] | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; warned that the Doc holds a different text |
| CB-002 | `earlier_events` 3 | tool, file_edits/F04, A and B | [0] | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; warned that the Doc holds a different text |
| CB-002 | `earlier_events` 16 | tool_footer, B: doc_edits/D16, B | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has |
| CB-004 | `earlier_events` 9 | tool_footer, A: doc_edits/D01, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; the file took a line from an export without the code's backticks |
| CB-009 | `earlier_events` 9 | tool, file_edits/F09, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; warned that the Doc holds a different text |
| CB-010 | `earlier_events` 1 | tool, doc_edits/D11, A and B | [0] | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; the file took a line from an export without the code's backticks |
| CB-011 | `events` 3 | tool, file_edits/F08, A | 0 | Google's answer | the last export it read in the command was not the export the Doc settled on |

Each edit by layer, as applied / refused by Google / not applicable, the wordings of one edit added up (the status
file's `edit_outcomes` has each). An edit whose requests fall in more than one class of range has a row for each
class, counted from the requests the case files hold and the Doc before each; `-` for a class is an edit with one
class, or a file edit. The column of the footer-on runs counts the first of a case's two runs, as the status file
does:

| Edit | Class of the range | raw | tool | tool, footer on |
| --- | --- | --- | --- | --- |
| D01 change a word | - | 320 / 0 / 4 | 316 / 0 / 8 | 6 / 0 / 0 |
| D02 change a word | - | 77 / 0 / 0 | 80 / 0 / 0 | 6 / 0 / 0 |
| D03 add a line after a code line by a paragraph break (and 22 wordings more, by the unit) | - | 320 / 0 / 4 | 316 / 0 / 8 | 6 / 0 / 0 |
| D04 add a paragraph after the paragraph that holds the prose line, by a paragraph break | - | 77 / 0 / 0 | 80 / 0 / 0 | 6 / 0 / 0 |
| D05 delete a code line and the break that ends it (and 22 wordings more, by the unit) | the range holds one of a block's two marks U+E907 | 0 / 151 / 0 | 0 / 49 / 0 | 0 / 0 / 0 |
| D05 delete a code line and the break that ends it (and 22 wordings more, by the unit) | the range holds its segment's last newline | 0 / 12 / 0 | 0 / 13 / 0 | 0 / 1 / 0 |
| D05 delete a code line and the break that ends it (and 22 wordings more, by the unit) | the range holds neither | 157 / 0 / 4 | 254 / 0 / 8 | 5 / 0 / 0 |
| D06 split a code line by a paragraph break (and 21 wordings more, by the unit) | - | 69 / 0 / 2 | 72 / 0 / 2 | 6 / 0 / 0 |
| D07 join a code line to what follows it by deleting the break that ends it (and 21 wordings more, by the unit) | the range holds its segment's last newline | 0 / 2 / 0 | 0 / 2 / 0 | 0 / 1 / 0 |
| D07 join a code line to what follows it by deleting the break that ends it (and 21 wordings more, by the unit) | the range holds neither | 66 / 1 / 2 | 70 / 0 / 2 | 5 / 0 / 0 |
| D08 a paragraph at the start by a paragraph break | - | 76 / 0 / 0 | 79 / 0 / 0 | 6 / 0 / 0 |
| D09 a paragraph at the end of the content by a paragraph break | - | 76 / 0 / 0 | 79 / 0 / 0 | 6 / 0 / 0 |
| D10 a formatting change: bold | - | 320 / 0 / 4 | 316 / 0 / 8 | 6 / 0 / 0 |
| D11 a formatting change: bold | - | 77 / 0 / 0 | 80 / 0 / 0 | 6 / 0 / 0 |
| D12 split a code line by U+000B (and 21 wordings more, by the unit) | - | 69 / 0 / 2 | 72 / 0 / 2 | 6 / 0 / 0 |
| D13 split a prose line by U+000B | - | 74 / 0 / 0 | 77 / 0 / 0 | 6 / 0 / 0 |
| D14 text right after the block's opening mark U+E907 | - | 36 / 0 / 0 | 14 / 0 / 25 | 0 / 0 / 3 |
| D15 text right before the block's opening mark U+E907 | - | 0 / 36 / 0 | 0 / 14 / 25 | 0 / 0 / 3 |
| D16 a line after the last code line that holds text, by a paragraph break (and 20 wordings more, by the unit) | - | 67 / 0 / 1 | 70 / 0 / 1 | 6 / 0 / 0 |
| D17 text in the middle of a code line (and 21 wordings more, by the unit) | - | 69 / 0 / 2 | 72 / 0 / 2 | 6 / 0 / 0 |
| D18 delete the paragraph that holds the prose line, and its paragraph break | the range holds its segment's last newline | 0 / 1 / 0 | 0 / 2 / 0 | 0 / 0 / 0 |
| D18 delete the paragraph that holds the prose line, and its paragraph break | the range holds neither | 76 / 0 / 0 | 78 / 0 / 0 | 6 / 0 / 0 |
| D19 split a prose paragraph by a paragraph break | - | 74 / 0 / 0 | 77 / 0 / 0 | 6 / 0 / 0 |
| D20 join the paragraph that holds the prose line to whatever follows it by deleting its paragraph break | the range holds its segment's last newline | 0 / 1 / 0 | 0 / 2 / 0 | 0 / 0 / 0 |
| D20 join the paragraph that holds the prose line to whatever follows it by deleting its paragraph break | the range holds neither | 73 / 0 / 0 | 75 / 0 / 0 | 6 / 0 / 0 |
| D21 add a line after a code line by U+000B, as a code run holds its lines | - | 35 / 0 / 0 | 38 / 0 / 0 | 3 / 0 / 0 |
| D22 a line after the last code line that holds text, by U+000B | - | 35 / 0 / 0 | 38 / 0 / 0 | 3 / 0 / 0 |
| D23 delete the whole code block, its marks U+E907 included; a code run, its whole paragraph | the range holds both marks U+E907 of a block | 33 / 2 / 0 | 13 / 0 / 0 | 0 / 0 / 0 |
| D23 delete the whole code block, its marks U+E907 included; a code run, its whole paragraph | the range holds neither | 0 / 0 / 0 | 25 / 0 / 0 | 3 / 0 / 0 |
| D25 a formatting change: italic | - | 73 / 0 / 2 | 76 / 0 / 2 | 6 / 0 / 0 |
| D26 a formatting change: strikethrough | - | 73 / 0 / 2 | 76 / 0 / 2 | 6 / 0 / 0 |
| D27 a formatting change: a link on a word | - | 73 / 0 / 2 | 76 / 0 / 2 | 6 / 0 / 0 |
| D28 a formatting change: the font Roboto Mono on a word | - | 73 / 0 / 2 | 76 / 0 / 2 | 6 / 0 / 0 |
| D29 a formatting change: a red text colour | - | 73 / 0 / 2 | 76 / 0 / 2 | 6 / 0 / 0 |
| D30 the prose paragraph made HEADING_2 | - | 22 / 0 / 0 | 22 / 0 / 0 | 5 / 0 / 0 |
| D31 the heading's paragraph made NORMAL_TEXT | - | 3 / 0 / 0 | 3 / 0 / 0 | 1 / 0 / 0 |
| D32 the prose paragraph made TITLE | - | 22 / 0 / 0 | 22 / 0 / 0 | 5 / 0 / 0 |
| D33 the prose paragraph indented 36 points | - | 22 / 0 / 0 | 22 / 0 / 0 | 5 / 0 / 0 |
| D34 the prose paragraph made a bullet | - | 22 / 0 / 0 | 22 / 0 / 0 | 5 / 0 / 0 |
| D35 the bullet taken off a list item (and 1 wordings more, by the unit) | - | 9 / 0 / 0 | 9 / 0 / 0 | 1 / 0 / 0 |
| D36 a table row inserted below the cell's | - | 2 / 0 / 0 | 2 / 0 / 0 | 1 / 0 / 0 |
| D37 the cell's table row deleted | - | 2 / 0 / 0 | 2 / 0 / 0 | 1 / 0 / 0 |
| D38 a table column inserted right of the cell's | - | 2 / 0 / 0 | 2 / 0 / 0 | 1 / 0 / 0 |
| D39 a table of two rows and two columns inserted at the end of the content | - | 22 / 0 / 0 | 22 / 0 / 0 | 5 / 0 / 0 |
| D40 an image inserted at the end of the content | - | 22 / 0 / 0 | 22 / 0 / 0 | 5 / 0 / 0 |
| D41 a footnote made at the end of the prose paragraph | - | 22 / 0 / 0 | 22 / 0 / 0 | 5 / 0 / 0 |
| D42 a page break inserted at the end of the content | - | 22 / 0 / 0 | 22 / 0 / 0 | 5 / 0 / 0 |
| D43 a section break inserted at the end of the content | - | 22 / 0 / 0 | 22 / 0 / 0 | 5 / 0 / 0 |
| D44 delete everything in the body | the range holds both marks U+E907 of a block | 37 / 0 / 0 | 14 / 0 / 0 | 0 / 0 / 0 |
| D44 delete everything in the body | the range holds its segment's last newline | 2 / 0 / 0 | 2 / 0 / 0 | 1 / 0 / 0 |
| D44 delete everything in the body | the range holds neither | 36 / 0 / 1 | 62 / 0 / 1 | 5 / 0 / 0 |
| D70 change a word, then `pull` alone in place of `sync` | - | - | 6 / 0 / 0 | 6 / 0 / 0 |
| D80 text inside the footer, after its label | - | - | - | 6 / 0 / 0 |
| D81 a paragraph after the footer, at the Doc's very end, by a paragraph break | - | - | - | 6 / 0 / 0 |
| D90 text on a blank code line | - | 1 / 0 / 0 | 1 / 0 / 0 | - |
| D91 a first code line in an empty block: by a paragraph break after the opening mark, or as text in the empty paragraph where the Doc holds no mark | - | 1 / 0 / 0 | 1 / 0 / 0 | - |
| D92 text between two blocks back to back: right after the first block's closing mark U+E907, or right after its last line where the Doc holds no mark | - | 1 / 0 / 0 | 1 / 0 / 0 | - |
| D93 delete the footnote's number in the text (and 1 wordings more, by the unit) | - | 2 / 0 / 0 | 2 / 0 / 0 | - |
| F01 change a word | - | - | 324 / 0 / 0 | 6 / 0 / 0 |
| F02 change a word | - | - | 80 / 0 / 0 | 6 / 0 / 0 |
| F03 add a line after a code line (and 22 wordings more, by the unit) | - | - | 324 / 0 / 0 | 6 / 0 / 0 |
| F04 add a blank line and a paragraph after the prose line | - | - | 80 / 0 / 0 | 6 / 0 / 0 |
| F05 delete a code line (and 21 wordings more, by the unit) | - | - | 74 / 0 / 0 | 6 / 0 / 0 |
| F06 split a code line in two (and 21 wordings more, by the unit) | - | - | 74 / 0 / 0 | 6 / 0 / 0 |
| F07 join a code line to the next line, which holds text and is no fence line (and 21 wordings more, by the unit) | - | - | 50 / 0 / 24 | 5 / 0 / 1 |
| F08 a paragraph at the start | - | - | 79 / 0 / 0 | 6 / 0 / 0 |
| F09 a blank line and a line of text at the end of the content | - | - | 79 / 0 / 0 | 6 / 0 / 0 |
| F10 a formatting change: bold | - | - | 77 / 0 / 0 | 6 / 0 / 0 |
| F11 a line after the last code line that holds text (and 20 wordings more, by the unit) | - | - | 71 / 0 / 0 | 6 / 0 / 0 |
| F12 delete a prose line | - | - | 77 / 0 / 0 | 6 / 0 / 0 |
| F13 split a prose line in two | - | - | 77 / 0 / 0 | 6 / 0 / 0 |
| F14 join two prose lines of one paragraph | - | - | 1 / 0 / 0 | - |
| F15 join a prose line to the next line that holds text, whatever it is: a fence opener, a code line, a list item | - | - | 76 / 0 / 1 | 6 / 0 / 0 |
| F21 a new fenced block with a language at the end of the content | - | - | 6 / 0 / 0 | 2 / 0 / 0 |
| F22 delete a whole fenced block, its fence lines included | - | - | 34 / 0 / 0 | 3 / 0 / 0 |
| F23 tick an open box | - | - | 8 / 0 / 0 | - |
| F24 untick a ticked box | - | - | 5 / 0 / 0 | - |
| F25 an open box made a resolved box | - | - | 8 / 0 / 0 | - |
| F26 a resolved box made a ticked box | - | - | 3 / 0 / 0 | - |
| F27 change a fence's language and nothing else | - | - | 31 / 0 / 0 | 3 / 0 / 0 |
| F28 remove one backslash escape and nothing else: `\_` | - | - | 3 / 0 / 0 | - |
| F29 add a paragraph that holds markup: a path with backslashes, asterisks between digits, underscores, a link with parentheses, an entity, an emoji, a code span holding a backtick | - | - | 22 / 0 / 0 | 5 / 0 / 0 |
| F30 the prose paragraph made a heading | - | - | 22 / 0 / 0 | 5 / 0 / 0 |
| F31 the prose paragraph made a list item | - | - | 22 / 0 / 0 | 5 / 0 / 0 |
| F32 a heading's level changed: one more number sign | - | - | 2 / 0 / 0 | 1 / 0 / 0 |
| F33 a bullet item made an ordered item | - | - | 4 / 0 / 0 | 1 / 0 / 0 |
| F34 a bullet's marker changed from - to * | - | - | 4 / 0 / 0 | 1 / 0 / 0 |
| F35 the last list item indented two spaces more (and 1 wordings more, by the unit) | - | - | 8 / 0 / 0 | 1 / 0 / 0 |
| F36 a nested list item moved out by two spaces | - | - | 1 / 0 / 0 | - |
| F37 a code line and the line after it change places (and 21 wordings more, by the unit) | - | - | 50 / 0 / 24 | 5 / 0 / 1 |
| F38 the prose paragraph moved to the end of the content | - | - | 22 / 0 / 0 | 5 / 0 / 0 |
| F39 change a word in the line that holds the unit's container | - | - | 6 / 0 / 0 | 1 / 0 / 0 |
| F40 two edits far apart in one sync: a word of the prose line, and a paragraph at the end of the content | - | - | 22 / 0 / 0 | 5 / 0 / 0 |
| F41 delete everything | - | - | 78 / 0 / 0 | 6 / 0 / 0 |
| F43 two trailing spaces added to the prose line and nothing else | - | - | 22 / 0 / 0 | 5 / 0 / 0 |
| F44 the first blank line doubled and nothing else | - | - | 22 / 0 / 0 | 5 / 0 / 0 |
| F61 a word of the unit changed in the Doc and a word of the prose in the file, then one `sync` | - | - | 10 / 0 / 0 | 6 / 0 / 0 |
| F62 the same word changed on both sides, each to another text; `sync`, the markers taken out of the file with the file's side kept, `sync` again | - | - | 10 / 0 / 0 | 6 / 0 / 0 |
| F63 a line added after the same code line on both sides, then one `sync` (and 7 wordings more, by the unit) | - | - | 10 / 0 / 0 | 6 / 0 / 0 |
| F64 a code line deleted in the Doc and a word of it changed in the file, then one `sync` (and 7 wordings more, by the unit) | - | - | 10 / 0 / 0 | 6 / 0 / 0 |
| F65 the same word changed to the same text on both sides, then one `sync` | - | - | 10 / 0 / 0 | 6 / 0 / 0 |
| F66 a paragraph added at the end of the content on both sides, then one `sync` | - | - | 10 / 0 / 0 | 6 / 0 / 0 |
| F70 change a word, then `push` alone in place of `sync` | - | - | 6 / 0 / 0 | 6 / 0 / 0 |
| F80 text inside the footer, after its label | - | - | - | 6 / 0 / 0 |
| F81 a paragraph after the footer, at the file's very end | - | - | - | 6 / 0 / 0 |
| F93 change a word of the footnote's text (and 1 wordings more, by the unit) | - | - | 2 / 0 / 0 | - |

The info string of a fence, in the file and in the raw layer's export, of the 221 cases whose file and whose export
hold one fenced block with one (a test computes this table again from the exports, and fails where one info string
comes back two ways):

| In the file | In the export | Cases |
| --- | --- | --- |
| `python` | `py` | 149 |
| `text` | none | 7 |
| `c++` | `c` | 5 |
| `js` | `js` | 4 |
| `html` | `html` | 3 |
| `123` | none | 1 |
| `PYTHON` | `py` | 1 |
| `Python` | `py` | 1 |
| `bash` | `sh` | 1 |
| `c` | `c` | 1 |
| `c#` | `c#` | 1 |
| `cpp` | `c` | 1 |
| `cs` | none | 1 |
| `csharp` | `c#` | 1 |
| `css` | `css` | 1 |
| `diff` | none | 1 |
| `dockerfile` | none | 1 |
| `go` | `go` | 1 |
| `java` | `java` | 1 |
| `javascript` | `js` | 1 |
| `json` | `json` | 1 |
| `kotlin` | `kotlin` | 1 |
| `lang=python` | none | 1 |
| `makefile` | none | 1 |
| `markdown` | none | 1 |
| `math` | none | 1 |
| `md` | none | 1 |
| `mermaid` | none | 1 |
| `nosuchlang` | none | 1 |
| `objective-c` | none | 1 |
| `php` | `php` | 1 |
| `plaintext` | none | 1 |
| `powershell` | none | 1 |
| `py` | `py` | 1 |
| `py\thon &amp; <b>` | none | 1 |
| `py'th'on` | none | 1 |
| `py'thon` | none | 1 |
| `python title="example.py" {1,3}` | none | 1 |
| `python,linenos` | none | 1 |
| `python:app.py` | none | 1 |
| `rb` | none | 1 |
| `ruby` | none | 1 |
| `rust` | `rust` | 1 |
| `scala` | none | 1 |
| `sh` | `sh` | 1 |
| `shell` | `sh` | 1 |
| `sql` | `sql` | 1 |
| `swift` | `swift` | 1 |
| `toml` | none | 1 |
| `ts` | `ts` | 1 |
| `typescript` | `ts` | 1 |
| `xml` | `xml` | 1 |
| `xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx...` | none | 1 |
| `yaml` | none | 1 |
| `yml` | none | 1 |
| `zsh` | `sh` | 1 |
| `{.python .numberLines}` | none | 1 |
| `\u043f\u0438\u0442\u043e\u043d` | none | 1 |

What no case holds (`HOLES` in [cases.py](cases.py)):

- a file group: a case is one markdown file, and the recorder writes, resets and compares that one file; FG-001 holds
  only the line a file group's mark is written as
- every hand edit: the steps are HAND_STEPS, and the maintainer runs them (the recorder's `hand`)
- a comment made in the Doc, and a suggestion made through an API: neither is a request the recorder sends
- a Doc edit inside a footnote's text, a header or a footer of the Doc: the recorder reads and edits the body
- an edit that ticks a checkbox in the Doc: the Docs API has no request that does it (the hand step H8); the file side
  has it (F23 to F26)
- an item nested or moved out in the Doc: the Docs API nests by a tab typed before the item, which is no edit of the
  kind the editor's Tab key makes (the hand step H9); the file side has it (F35, F36)
- addition 70 of the review, an image whose address is a `data:` URI holding a PNG: the record's leak check reads a
  long base64 text as an id and the mask would store it as a digest, so the input could not be kept as it is; what
  Google answers with for an image is such an address, and IM-001 records it
- `--edits-only`; a Doc edit and a file edit in one sync outside the cases of BOTH_SIDES; `pull` and `push` outside
  the cases of FRESH; three or more commands in a row beyond edit, command, `sync`
- an edit of any kind on the cases of the tier IMPORT, and all but six on the tier CORE (`TIERS`)
- an image whose address Google cannot fetch is IM-003 alone; an image by upload, a drawing and a chart are made in
  the editor (the hand step H15)
- a file near the Docs size limit: TX-581 and TX-592 are the longest, about a megabyte
- the branches of push_form, normalize, _fold_code_runs, replay and plan_edits no case reaches: the recorder's
  `coverage` writes them to [record/\_coverage.json](record/_coverage.json) after the recording

The list is the frozen file's: its line on hand edits names steps and a command that [hand.py](hand.py) has since
superseded.

Sections of [docs/features.md](../../docs/features.md) no case stands for (`SECTION_HOLES`):

- commonmark 1.1 What is Markdown?: prose about the spec: it holds no markdown to send
- commonmark 1.2 Why is a spec needed?: prose about the spec: it holds no markdown to send
- commonmark 1.3 About this document: prose about the spec: it holds no markdown to send
- commonmark 3.2 Container blocks and leaf blocks: a definition of terms; what it defines is in the cases of 5.1 to 5.3
- commonmark Appendix: A parsing strategy: how a parser may work, not a feature
- gfm 1.1 What is GitHub Flavored Markdown?: prose about the spec: it holds no markdown to send
- gfm 1.2 What is Markdown?: prose about the spec: it holds no markdown to send
- gfm 1.3 Why is a spec needed?: prose about the spec: it holds no markdown to send
- gfm 1.4 About this document: prose about the spec: it holds no markdown to send
- gfm 3.2 Container blocks and leaf blocks: a definition of terms; what it defines is in the cases of 5.1 to 5.4
- gfm 5.2.1 Motivation: the reasons for the list item rule, with no markdown of its own

Rows of its converter table no case stands for (`ROW_HOLES`):

- Text typed in the Docs UI after a bold line: typed in the Docs editor: a hand edit, and none is recorded yet
- Native Docs "Code block" building block: made in the Docs editor only: the hand step H5, not recorded yet
- Comments and suggestions in the Doc: a comment needs the Drive comments API or the editor, and a suggestion the
  editor: the hand step H7, not recorded yet

<!-- generated: end -->

## Not covered

- What no case holds, with the reason: the three lists at the end of the block above. The lines of md2gdoc's text
  functions no case reaches are in [record/\_coverage.json](record/_coverage.json).
- The sections the block above lists as not finished: CB-379, TX-007 and TX-581 have no import, alone or combined.
- A code block's first line deleted by a range that leaves the block's opening mark alone, and a last line deleted
  by one that leaves the segment's last newline: the recorder sent no such range.
- Every edit by hand: the steps above are written and none is run; a person chip and a file chip are in no step.
  A Workspace account. A file group, `--edits-only`, comments, a suggestion made through an API.
- Edits on the tiers CORE and IMPORT beyond the table above; with the footer on, a real clock, the edits of the
  cases outside `FOOTER_SAMPLE` and an id shape no run got.
- What a reset may hide: the Doc keeps its id, its revision history and its Drive version through every scenario.
  The two measurements above cover two scenarios a case and a small sample, not every scenario.
- The selection by running again: a behaviour that shows in one run of three is in `events`, not in `observed`.
- A run killed with SIGKILL, or a machine that stops: the cases in progress leave files the status file does not
  count, and the tests fail on them until `run` is started again, which records those cases again.
- The connector route, any import but `files.update` and `files.create`, `files.create` with edits, and md2gdoc
  as a subprocess: it is called in the recorder's process.
