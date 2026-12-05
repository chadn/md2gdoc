# The round-trip record

What Google Docs and md2gdoc really do with markdown on the way to a Doc, under an edit, and on the way back, written
down by live runs and kept as files the tests replay with no network. Made for PT-066, step 1 of the plan in
[chadkit/work/PT-066.md](../../chadkit/work/PT-066.md). This part is a pilot: 32 code block cases and 3 line ending
cases. The record holds what was observed, never what should happen; nothing in it is marked right or wrong.

- [cases.py](cases.py): the cases as Python data, so that no editor touches a trailing space or a tab: the markdown,
  the edits, the samples, what each case is for (`COVERS`) and what the pilot leaves out (`HOLES`).
- [record.py](record.py): the live recorder and the offline replay; [report.py](report.py) writes the block below.
- [store.py](store.py): the form a case's record takes on disk, each repeated value kept once.
- [record/](record/): one JSON file a case, written by the recorder only, with
  [record/_status.json](record/_status.json) (the runs and the counts),
  [record/_combined.json](record/_combined.json), [record/_coverage.json](record/_coverage.json) and
  [record/_shared.json](record/_shared.json) (the values two or more case files hold).
- [tests/test_roundtrip.py](../test_roundtrip.py): the offline checks.

## Layers, scenarios, runs

- **raw**: Google alone. The case's bytes go to a reused Doc by `files.update`, the `text/markdown` export is read,
  and each Doc edit is made by the Docs API (`batchUpdate`) on a new import of the same bytes. No text function of
  [md2gdoc.py](../../md2gdoc.py) runs. `raw_create` holds the import alone through `files.create`, for six cases.
- **tool**: md2gdoc as a user runs it, `md2gdoc.main(argv)` in a temporary folder: `init --no-footer`, `sync` again,
  then each Doc edit and each file edit followed by `sync`, every call to Google kept with its answer.
  `tool_footer` is the same with the footer on, under The footer.

A scenario is one thing tried from a known state: the import, `sync` again, one edit. On the tool layer `init`
creates one Doc in each of a case's two runs, and every scenario but the run's first starts from a **reset**: the Doc
is given again every write `init` made, the file and the state file are put back byte for byte, and the export is
read until two reads agree and equal the export read after `init`. `before_equals_init` says whether the Doc's
`documents.get` was then the one after `init`, list ids numbered alike; when not, `before` holds it. Whether a reset
Doc behaves as a new one is measured, not assumed:

- One scenario of each run comes right after `init`, another one in each run (`first_keys()`), so two scenarios a
  case have one run on a new Doc and one on a reset Doc. `agreement.first_after_init` says whether they agreed.
- `run --fresh` runs four scenarios of three cases, and with the footer on two of two cases, each on a Doc that
  `init` has just created by a real `files.create`, and compares each with the recorded result: `tool_fresh`.

Every scenario is run twice, the raw layer on one reused Doc, the tool layer on two Docs. Its result is written only
when two runs agree byte for byte, keys that open with an underscore aside. When they disagree it is run up to 3
more times until two agree. **That is a selection**: `agreement.runs_of_the_others` lists each scenario that took
more than two runs, and every run that gave something else is an event. A scenario no two of five runs agree on is
left out of `observed` and named in `agreement.unstable`; the case's other scenarios are kept. The two `init` runs
must agree too; when they do not a third Doc is created and the odd one is an event.

## Events

`events` in a case's file holds what one run saw and the result does not show, each with `at`, `recorder`, `layer`,
`scenario`, `run`, `kind`, `cause`, `sent`, `saw` (the whole run, for a run that differs), `did`, `places`, `acted`.

| `kind` | What happened |
| --- | --- |
| `run_differs` | A run of a scenario gave another result than the two that agreed |
| `no_two_runs_agree` | Each run of a scenario that stayed unstable |
| `error_in_command` | md2gdoc met a 429, a 5xx, a rate limit or no answer inside a command; the scenario ran again |
| `transient_read` | A read of the export by the recorder, while it settled, that was not the settled one |
| `reset_differs` | After a reset the export was the one after `init` and the `documents.get` was not |

`cause` is decided from both runs compared (`cause_of()`): `Google's answer` only where the first thing that
differs is something Google sent, a read before the command or the answer to the same call with the same input;
`not known` where md2gdoc sent something else after the same answers or either run did not end as a command ends.
`acted` lists what md2gdoc did in that run and the result does not show (`acted()`): an export without the code's
backticks read, a push refused, a conflict, a file or a snapshot that took a line of such an export, a pull where
the result pushes. The index below lists every event with a non-empty `acted`.

`earlier_events` holds the events of the recordings before this one, moved there by the recorder's `begin`, each
with `recorded_by`, the recorder state of the section whose run covered its time. Recorder 2's and 3's causes were
given again from what each event shows (`as_earlier()`); recorder 1's, `the clock` and the numbering of list ids
were read from data no longer in the record and are kept as they were. No event is removed; the status file holds
a digest of each case's two lists (`events_sha256`), written only by the run that records the case.

## Retries and settling

Inside an md2gdoc command the recorder tries no call again: an error goes to md2gdoc as its own `Drive` would give
it and is an `error_in_command` event. The recorder's own calls are tried again up to 7 times (`_tries`,
`_settle.tried_again`). An exception of the recorder's own inside a call md2gdoc makes is `RecorderFault`, which
ends the recorder process and is never kept as md2gdoc's.

After a write the recorder reads the export every 2 seconds: after an edit with a `check` text, until two reads
agree and show it; after a reset, until two agree and equal the export after `init`; after a raw import, until two
agree and are not the export read before it; otherwise **three equal reads, which prove nothing about the write
being in them**. Each read that was not the settled one is a `transient_read` event.

## The footer

The plain tool layer runs with `--no-footer` because with the footer on what md2gdoc sends depends on the Doc's id:
the footer's third line is the Doc's link, and an id with a `_` next to a `-` makes that a line the edit path does
not write, so the push is a whole replace (a test shows it with made-up ids). Of the three cases whose two Docs
differ, that fits CB-001 and LE-001; CB-013 is not explained.
`tool_footer` holds, for each of the case's two Docs, `init`
with the footer on and `sync` again, and for the six cases of `FOOTER_SAMPLE` every edit, with four edits of its own:
D80 and F80 inside the footer, D81 and F81 under it. The two runs need not agree; both are kept with `id_shape`, the
id with every letter and digit as `0`. `differ` says whether they differed once the id's mask is out of both; a
scenario they differ on is run again on each Doc until two runs on it agree (`runs_again`). One that never does is
kept as that Doc's first run gave it and named in `no_two_runs_agreed`.

This `init` creates no Doc: its `files.create` is answered by `files.update` on the run's Doc (`_answered_by`); the
fresh sample compares that with a real `files.create`. The part runs by a clock of the recorder's, `CLOCK`, `init`
at `0000-00-00 00:00am ZZZ` and every later command a minute on, because md2gdoc's edit path rewrites only the
digits of the time that changed.

## The edits

An edit's `kind` says what is done and how; `target` says where: `code`, `prose`, `document`, `mark`, `footer`. A
Doc edit that adds or splits a line names what it inserts (`by`): on the raw layer a code block's lines are
paragraphs, on the tool layer a block md2gdoc sent is one paragraph, a code run, whose lines end in U+000B. So
D03, D06 and D16 put a paragraph break into a code run there, and D21, D12 and D22 add or split a line as the run
holds one. "At the end" is the end of the content, above the footer. F14 joins two prose lines of one paragraph
(CB-032 and the line ending cases only); F15 joins a prose line to whatever follows. F07 has no place where the
next line is blank or a fence line, D18 none where its needle is only the end of a paragraph. An edit that takes a
line end with it has a needle for each form (`alts`), and `used` says which found the place.

`landed` says where an edit landed. For a Doc edit: the paragraphs that differ before and after it (`at`, `before`,
`after`); `text_is_the_request_applied`, whether the text after is exactly the requests applied to the text before;
`rest_equals_before`, whether every other element of the body, styles and lists included, is as before. For a file
edit: the lines that differ. Tests compute both again and check the place against the name, as far as this table
allows. The names are in [cases.py](cases.py), which the record's hash holds as it is, so they stay until the next
recording. Where an edit's name says more than it did:

| Edit | Where | What `landed` shows |
| --- | --- | --- |
| D04 add a paragraph after a prose paragraph | CB-032 on both layers, CB-023 on the tool layer | The needle ends mid-paragraph: the paragraph is split, and what followed the needle follows the new text |
| D16 a line after the block's last line | CB-013 on both layers; CB-024 on the tool layer | CB-013: after `beta = 2`, and a blank code line still follows. CB-024: the Doc is one paragraph, which is split between the two blocks |
| F11 a code line after the block's last line | CB-013 | Before the block's last line, which is blank |
| D91 a first code line in an empty block | CB-016 on the tool layer | The Doc holds no block: `INSIDE` goes into the empty paragraph, with no paragraph break |
| D92 text right after the first block's closing mark | CB-024 on the tool layer | The Doc holds no mark: the text lands after `beta = 2`, inside the one paragraph that holds both blocks |
| F09 a paragraph at the end of the content | CB-027 | The fence is never closed, so the paragraph is inside it |
| F15 join a prose line to the next line | CB-022 | Joins `> Quote before.` to the bare `>` line |
| F15 | every case | Its target, "prose and what follows", is checked by no test |
| D15, refused by Google everywhere (`EXPECTED_REFUSED`) | every case | `text_is_the_request_applied` is true: a refused edit is held against no request, and the text did not change |

Also as recorded and not to be changed now: `HOLES` in [cases.py](cases.py) says 31 code block cases where there
are 32, and a comment there cites a brief that is not in the tree; a reset reads the Doc up to four times until it
is the one after `init` and keeps no event for the reads before the last.

## Running the recorder

It writes to Google with the default md2gdoc profile. One recorder command runs at a time, by a lock in md2gdoc's
config directory, where `roundtrip/pool.json` keeps the ids of the reused Docs.

```text
python3 tests/roundtrip/record.py begin --why "..."
uv run --script tests/roundtrip/record.py run [--only ID ...] [--layer raw|tool|both] [--jobs N]
uv run --script tests/roundtrip/record.py run --route create
uv run --script tests/roundtrip/record.py combined
uv run --script tests/roundtrip/record.py run --fresh
uv run --script tests/roundtrip/record.py drift --sample N [--seed S] [--layer ...] [--jobs N]
python3 tests/roundtrip/record.py repack | coverage | status
python3 tests/roundtrip/report.py readme [--check]
python3 tests/roundtrip/record.py list | events [--only ID ...] | show ID [PATH]
```

A recording is `begin`, then the five commands after it with [record.py](record.py), [cases.py](cases.py) and
[store.py](store.py) unchanged throughout: each section carries the SHA-256 of the three, and a test fails when the
three files in the tree do not hash to it. A fault of the recorder means `begin` again, not a patch and a partial
run. The recorder's own `readme` and `generated()` are dead code until the next recording: [report.py](report.py)
writes the block, with the lines the recorder's would have and what was added after it was frozen.

- `--jobs N` runs N recorder processes, each with its own reused Doc. A process that ends early has its remaining
  cases run by the parent; at its end a run trashes the Docs its own processes created and left, by id.
- `combined` sends every raw-layer case in one text and says for each whether its part of the export equals the
  export it gave alone, blank lines at the ends aside.
- `drift` runs a sample again, once, and prints every place that moved; it changes no result. It compares `observed`
  of `raw`, `tool` and `tool_footer` only, without the keys that open with an underscore, and reads no event:
  those keys, the events, `raw_create`, `tool_fresh` and the combined run are checked only by recording again.
- The others call nothing at Google. `show CB-001 tool/observed/doc_edits/D01` prints a part with every pointer
  followed. `repack` moves what two case files hold into the shared file.
- A recording may create 3 Docs a case (`DOCS_PER_CASE`), the fresh samples beside it; a test fails above that,
  and `docs` in the status file also counts earlier recordings and smoke runs (`status --uncounted N --why ...`).

## A case file

`id`, `feature`, `title`, `covers`, `input`, `account` (a personal Google account, the only kind tried), `events`,
`earlier_events`, the sections, `hand` (for edits a person makes in the Docs editor; empty so far) and `store`. A
stored text is `{"text": ..., "odd": [...]}`: the string in ASCII JSON, so a tab is `\t`, and its odd characters by
name and line. A section has `route`, `md2gdoc` (the commit, and whether [md2gdoc.py](../../md2gdoc.py) differed from
it), `recorder`, `input_sha256` (what [cases.py](cases.py) gave it; a test fails when that changed), `runs`, `digest`
and `agreement`, and `observed`:

| Field | Meaning |
| --- | --- |
| raw `import` | The first import: `export`, `documents.get`, `route` |
| raw `edits.<id>` | `edit`; `before_equals_import`, `before`; `used`, `requests`; `error` when Google refused; `not_applicable` when no needle is in the Doc; `after`, the export and Doc; `landed`; `route` |
| tool `init` | The command, `file_after`, `state`, `export_after`, `documents.get` |
| tool `sync_again` | The command, `reports_in_sync`, `file_changed`, `file_after`, `state_after` |
| tool `doc_edits.<id>` | As a raw edit, with `export_after_edit` and `documents.get_after_edit`; then `sync` |
| tool `file_edits.<id>` | `file_before_sync`, `landed`; then `sync` |
| tool, both | `sync`, the command; `file_after`, `state_after`, `export_after`, `documents.get` after it; `tool_last_read_equals_settled`; `route`, every write the Doc took |

`tool_footer` has `sample`, `clock`, `runs[]` (`run`, `id_shape`, times, `observed`), `differ`, `differences`,
`runs_again`, `no_two_runs_agreed`. `tool_fresh.observed.<scenario>` has `compared`, `equals_the_reset_result`,
`differences`, and the `init` and `scenario` as run when not equal. A command is `argv`, `exit`, `stdout`, `stderr`,
`route`, `wrote`, `crash` when md2gdoc raised anything but a message or a Google error, and `traffic`, each call to
`Drive` with its input and answer. A key that opens with an underscore is left out of the digest.

Masked, so that two runs agree and no id reaches the repository: a document id is zeros of its length (with the
footer on keeping each `_` and `-`), the footer's time is the clock's, revision, heading, list and object ids, names,
emails, Drive versions and the temporary, repository and home folders are words. From each `documents.get` the
title and the styles are dropped, `dropped_styles_sha256` their digest.

On disk ([store.py](store.py)) a value of 32 characters or more that a file holds more than once is kept once in
its `store` and pointed at with `$`; one that two files hold is in the shared file, pointed at with `~`. Nothing
is dropped: the recorder checks that a file unpacks to what it packed, and a test that each file is what the
recorder writes for what it holds.

## What the offline tests prove, and what only a live run does

`ReplayDrive` stands where md2gdoc's `Drive` stands and answers each call with the recorded answer, in order, only
when the input is the recorded input byte for byte; any other input raises `UnrecordedInput`. The tests run every
recorded command again this way. Computed again from other stored data, so that a changed byte fails even when
every digest was changed with it:

- Each command's `exit`, `stdout`, `stderr`, the file after it and `state_after`, from its `traffic`.
- An edit's `requests` and `used`, from the Doc before it; `file_before_sync`, from the file after `init`.
- `landed`, from the Doc before and after an edit, which ties an `after` to its case and its edit: one put there
  from another does not give the stored `landed`, the `check` text, or a text that is the requests applied.
- That every word of a Doc is in the export read with it, and after a `sync` that ended with exit code 0, in the
  file it left; `wrote`, `reports_in_sync`, `file_changed`, `tool_last_read_equals_settled`, each `route`.
- The status file's counts and `input_sha256`; `docs` from the runs listed; each case's events against
  `events_sha256`; the three hashed files against every section's stamp.
- `agreement.first_after_init` and that a scenario in `runs_of_the_others` has its event and the reverse; the
  footer's `differ` and `differences`, from its two runs; a footer run's `id_shape` against the masked id in its
  file; for a run that differs from a stored result, the event's `cause` and `acted`.
- That every section a case is due is there, and every edit that was made holds its Doc, export and `landed`.

Caught only by `drift` or a new recording, since nothing else stored says what they should be:

- An export in every character that is not part of a word, a backtick, a backslash, a fence, a blank line, where
  md2gdoc did not read that export in a command: `import.export` and `after.export` on the raw layer,
  `export_after_edit`, and `export_after` where no command follows.
- A `documents.get` in everything but its text: styles, lists, and outside the edited paragraphs its indexes.
- `error`, whether Google refused and its message; an answer in `traffic` where md2gdoc does not read it.
- An event and the status file's digest changed together, where what is changed is not its `cause` or `acted`;
  an event and the result it differs from exchanged, with the agreement and the digest; `_settle`, `_tries`,
  `_start`.
- `tool_fresh` where it says a scenario equals the recorded one; each run's own count of Docs in the status file;
  with the footer on, the `id_shape` of a second run stored as the first run with its own id shape.

## This recording

Every number and list here is written by [report.py](report.py) from the status file and the case files, and a
test fails when the block is stale. This is recorder 5's recording. Recorder 4's one whole recording before it was
set aside: F07 joined a code line to a fence closer or a blank line, D18 deleted half a paragraph, D91 did not name
its paragraph break, and the recorder's `coverage` failed. Its events are earlier events here.

<!-- generated from the status file and the case files by the report script's `readme`: start -->

- One recorder state made every section: recorder 5, SHA-256 opening 82eb6d3c9932 for [record.py](record.py),
  16cf72d1fb85 for [cases.py](cases.py), 25856b5a7860 for [store.py](store.py); a test holds the three files in the
  tree to those.
- 35 cases. Sections: raw 32, raw_create 6, tool 35, tool_footer 35, tool_fresh 3.
- Scenarios no two runs agreed on, left out of the results: none.
- Scenarios that took more than two runs: CB-012 tool doc_edits/D06 (3), CB-012 tool file_edits/F10 (3), CB-014 tool
  file_edits/F05 (3), CB-015 tool file_edits/F12 (3), CB-023 tool doc_edits/D13 (3), CB-023 tool file_edits/F15 (3),
  CB-026 tool doc_edits/D02 (3), CB-030 tool doc_edits/D05 (3), CB-031 tool doc_edits/D10 (3), CB-031 tool
  file_edits/F11 (3), CB-032 tool sync_again (3), LE-001 tool doc_edits/D02 (3), LE-001 tool doc_edits/D12 (3).
- 65456 calls to Google in 165 minutes of recorder runs; 14 of the recorder's own calls tried again.
- Docs created by this recording: 86, 2.46 a case, the limit 3; beside it 16 by the fresh samples and 6 by the smoke
  runs before it; 219 by the earlier recordings; 327 in all.
- Events of this recording: error_in_command 2, run_differs 17, transient_read 43. By cause: Google's answer 62.
- Events of earlier recordings, kept: 173. recorder 1 13, recorder 2 36, recorder 3 90, recorder 4 34. By cause:
  Google's answer 72, not known 2, the clock 19, the old recorder's stdout pollution 6, the recorder's own fault 74.
- A reset Doc against a new one. First after `init`: 66 compared, 66 agreed at once; 4 were edits with no place. Fresh
  sample: 12 of 12 equal. Fresh sample with the footer on: 4 of 4 equal.
- Footer on, the two Docs of a case: 35 cases, differing once the id's mask is out: CB-001, CB-013, LE-001.
- `files.create` against `files.update`, the import alone: 6 cases compared; same export and Doc: CB-001, CB-007,
  CB-016, CB-018, CB-027, CB-029; differ: none.
- The combined run: 32 cases in one text; differing from the export alone: none.
- `drift --layer raw --route update --jobs 8 --seed 1796489011`: 8 sections of 8 cases compared, 0 places moved.
- `drift --layer tool --route update --jobs 4 --seed 1796489304`: 8 sections of 4 cases compared, 0 places moved.
- 3310071 bytes in 38 files, 94573 a case.

Stored results that rest on a read that was not the settled one: two runs agreed, and in both the last export md2gdoc
read in the command was not the export the Doc settled on (`tool_last_read_equals_settled` is false).

- CB-012 tool doc_edits/D06 (split a code line by a paragraph break), exit 0: this stored result is NOT md2gdoc's
  usual behaviour for this edit. In the stored result: an export read in the command has none of the code's backticks,
  which the settled export has; the file took a line from an export without the code's backticks; an export without
  the code's backticks was stored as the snapshot. The run that gave something else: `events` 4 (run A, exit 0,
  nothing odd read). No such event has anything in `acted`, so the index below has no row for this scenario.

Runs in which md2gdoc acted on a wrong or one-off answer (`in` says which list of the case's file holds the event):

| Case | Event | Recorder | Layer, scenario, run | Exit | Cause | What md2gdoc did |
| --- | --- | --- | --- | --- | --- | --- |
| CB-001 | `events` 1 | 5 | tool_footer, A: file_edits/F01, A | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-001 | `events` 2 | 5 | tool_footer, B: file_edits/F06, B, again | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-001 | `earlier_events` 2 | 1 | tool, file_edits/F03, A and B | [0, 2] | Google's answer | a conflict, exit code 2; an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks |
| CB-001 | `earlier_events` 8 | 3 | tool_footer, B: doc_edits/D13, B | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; the file took a line from an export without the code's backticks |
| CB-001 | `earlier_events` 16 | 4 | tool_footer, A: file_edits/F07, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; warned that the Doc holds a different text |
| CB-002 | `earlier_events` 2 | 1 | tool, file_edits/F02, A and B | [0] | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; warned that the Doc holds a different text |
| CB-002 | `earlier_events` 3 | 1 | tool, file_edits/F04, A and B | [0] | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; warned that the Doc holds a different text |
| CB-002 | `earlier_events` 16 | 4 | tool_footer, B: doc_edits/D16, B | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has |
| CB-004 | `earlier_events` 9 | 3 | tool_footer, A: doc_edits/D01, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; the file took a line from an export without the code's backticks |
| CB-007 | `earlier_events` 14 | 2 | tool_footer, B: file_edits/F10, B, again | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3; the file took a line from an export without the code's backticks |
| CB-007 | `earlier_events` 20 | 3 | tool_footer, A: file_edits/F01, A | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-009 | `earlier_events` 2 | 1 | tool, file_edits/F04, A and B | [0, 3] | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-009 | `earlier_events` 9 | 2 | tool, file_edits/F09, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; warned that the Doc holds a different text |
| CB-010 | `earlier_events` 1 | 1 | tool, doc_edits/D11, A and B | [0] | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot; the file took a line from an export without the code's backticks |
| CB-010 | `earlier_events` 4 | 4 | tool, file_edits/F10, A | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-012 | `events` 5 | 5 | tool, file_edits/F10, B | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-014 | `events` 6 | 5 | tool, file_edits/F05, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot |
| CB-015 | `events` 1 | 5 | tool, file_edits/F12, B | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; an export without the code's backticks was stored as the snapshot |
| CB-015 | `earlier_events` 4 | 4 | tool, doc_edits/D03, B | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| CB-015 | `earlier_events` 5 | 4 | tool, doc_edits/D07, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| CB-015 | `earlier_events` 6 | 4 | tool, doc_edits/D18, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| CB-015 | `earlier_events` 7 | 4 | tool, doc_edits/D20, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| CB-023 | `events` 2 | 5 | tool, doc_edits/D13, B | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| CB-023 | `events` 3 | 5 | tool, file_edits/F15, A | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-026 | `events` 2 | 5 | tool, doc_edits/D02, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| CB-029 | `events` 7 | 5 | tool_footer, A: doc_edits/D06, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| CB-030 | `events` 4 | 5 | tool, doc_edits/D05, B | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| CB-031 | `events` 3 | 5 | tool, doc_edits/D10, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| CB-031 | `events` 4 | 5 | tool, file_edits/F11, A | 3 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; push refused, exit code 3 |
| CB-032 | `events` 2 | 5 | tool, sync_again, B | 0 | Google's answer | pulled, nothing to push, where the scenario's result pushes |
| LE-001 | `events` 3 | 5 | tool, doc_edits/D02, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |
| LE-001 | `events` 4 | 5 | tool, doc_edits/D12, A | 0 | Google's answer | an export read in the command has none of the code's backticks, which the settled export has; the file took a line from an export without the code's backticks; an export without the code's backticks was stored as the snapshot |

Each edit by layer, as applied / refused by Google / not applicable:

| Edit | raw | tool | tool, footer on |
| --- | --- | --- | --- |
| D01 change a word (code) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D02 change a word (prose) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D03 add a line after a code line by a paragraph break (code) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D04 add a paragraph after a prose paragraph by a paragraph break (prose) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D05 delete a code line and its line end (code) | 30 / 1 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D06 split a code line by a paragraph break (code) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D07 join a code line to the next by deleting its line end (code) | 30 / 1 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D08 a paragraph at the start by a paragraph break (document) | 32 / 0 / 0 | 35 / 0 / 0 | 6 / 0 / 0 |
| D09 a paragraph at the end of the content by a paragraph break (document) | 32 / 0 / 0 | 35 / 0 / 0 | 6 / 0 / 0 |
| D10 a formatting change: bold (code) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D11 a formatting change: bold (prose) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D12 split a code line by U+000B (code) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D13 split a prose line by U+000B (prose) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D14 text right after the block's opening mark U+E907 (mark) | 32 / 0 / 0 | 12 / 0 / 23 | 0 / 0 / 6 |
| D15 text right before the block's opening mark U+E907 (mark) | 0 / 32 / 0 | 0 / 12 / 23 | 0 / 0 / 6 |
| D16 a line after the block's last line by a paragraph break (code) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D17 text in the middle of a code line (code) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D18 delete a prose paragraph and its paragraph break (prose) | 29 / 1 / 1 | 29 / 1 / 4 | 6 / 0 / 0 |
| D19 split a prose paragraph by a paragraph break (prose) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D20 join a prose paragraph to whatever follows it by deleting its paragraph break (prose) | 29 / 1 / 1 | 31 / 1 / 2 | 6 / 0 / 0 |
| D21 add a line after a code line by U+000B, as a code run holds its lines (code) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D22 a line after the block's last line by U+000B (code) | 31 / 0 / 0 | 34 / 0 / 0 | 6 / 0 / 0 |
| D80 text inside the footer, after its label (footer) | - | - | 6 / 0 / 0 |
| D81 a paragraph after the footer, at the Doc's very end, by a paragraph break (footer) | - | - | 6 / 0 / 0 |
| D90 text on a blank code line (code) | 1 / 0 / 0 | 1 / 0 / 0 | - |
| D91 a first code line in an empty block by a paragraph break (mark) | 1 / 0 / 0 | 1 / 0 / 0 | - |
| D92 text right after the first block's closing mark U+E907 (mark) | 1 / 0 / 0 | 1 / 0 / 0 | - |
| F01 change a word (code) | - | 34 / 0 / 0 | 6 / 0 / 0 |
| F02 change a word (prose) | - | 34 / 0 / 0 | 6 / 0 / 0 |
| F03 add a code line after a code line (code) | - | 34 / 0 / 0 | 6 / 0 / 0 |
| F04 add a paragraph after a prose paragraph, a blank line before it (prose) | - | 34 / 0 / 0 | 6 / 0 / 0 |
| F05 delete a code line (code) | - | 34 / 0 / 0 | 6 / 0 / 0 |
| F06 split a code line in two (code) | - | 34 / 0 / 0 | 6 / 0 / 0 |
| F07 join a code line to the next code line of the block (code) | - | 30 / 0 / 4 | 6 / 0 / 0 |
| F08 a paragraph at the start (document) | - | 35 / 0 / 0 | 6 / 0 / 0 |
| F09 a paragraph at the end of the content (document) | - | 35 / 0 / 0 | 6 / 0 / 0 |
| F10 a formatting change: bold (prose) | - | 34 / 0 / 0 | 6 / 0 / 0 |
| F11 a code line after the block's last line (code) | - | 34 / 0 / 0 | 6 / 0 / 0 |
| F12 delete a prose line (prose) | - | 34 / 0 / 0 | 6 / 0 / 0 |
| F13 split a prose line in two (prose) | - | 34 / 0 / 0 | 6 / 0 / 0 |
| F14 join two prose lines of one paragraph (prose) | - | 1 / 0 / 0 | - |
| F15 join a prose line to the next line that is not blank, whatever it is: a fence opener, a code line, a list item (prose and what follows) | - | 33 / 0 / 1 | 6 / 0 / 0 |
| F80 text inside the footer, after its label (footer) | - | - | 6 / 0 / 0 |
| F81 a paragraph after the footer, at the file's very end (footer) | - | - | 6 / 0 / 0 |

<!-- generated: end -->

## Not covered

- Any feature but code blocks, the full code block set, the cases mapped to the CommonMark and GFM specs, hostile
  cases: `HOLES` in [cases.py](cases.py). The lines of md2gdoc's text functions no case reaches are in
  [record/_coverage.json](record/_coverage.json).
- Edits made by hand in the Docs editor (they go in `hand`); a Workspace account; edits in the combined run; a Doc
  edit and a file edit in one sync; a file group, `--edits-only`, `pull`, `push`, comments, suggestions; with the
  footer on, a real clock, the edits of the cases outside `FOOTER_SAMPLE` and an id shape no run got.
- What a reset may hide: the Doc keeps its id, its revision history and its Drive version through every scenario.
  The two measurements above cover two scenarios a case and a small sample, not every scenario.
- The selection by running again: a behaviour that shows in one run of three is in `events`, not in `observed`.
- The connector route, any import but `files.update` and `files.create`, `files.create` with edits, and md2gdoc
  as a subprocess: it is called in the recorder's process.
