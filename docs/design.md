# Design

The script's design, promoted from the PT-002 spike on 2026-10-21 and kept current by the tasks that build it
(PT-004 to PT-009). Setup is in `setup.md`; what else exists is in `similar.md`; feature status is in
`features.md`. The spike's evidence and sources stay in `chadkit/work/PT-002.md`.

## Goal and test case

Two-way sync between a local markdown task list, in one file or several, and one native Google Doc. Either side
may add a task, edit its text, or tick it done; the script reconciles both. The script is a reusable single-file
Python CLI, not tied to any repository's conventions. The first proof is a scratch Doc, not a real list.

## The API constraint

*The API constraint*: Google gives no way to write markdown into part of a gdoc. It is not what people expect of a
document API (PLR-20261222-10), and it decides how all work on the sync is done: md2gdoc can replace the whole gdoc,
or build each smaller edit from low-level requests whose result in a given place is known only once a run on Google
has shown it. Work on what md2gdoc sends to Google is costed by what must be proven on Google, not by lines of code:
PT-066, the build of the edit path, took over 126 session hours, and
[its retrospective](../chadkit/work/PT-078/retrospective-of-66.md) says where they went; PT-059 below is a one-line
case.

Markdown reaches a gdoc only through Google's import, which makes a new gdoc (`files.create`) or replaces the whole of
one (`files.update`), both Drive API calls ([Google API facts](#google-api-facts)); the Docs API has no request that
takes markdown or HTML (Google's
[requests reference](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/request)). The
whole replace can send any md, with what Google's import loses ([features.md](features.md)), at the cost option a
lists under [Whole-document replace](#whole-document-replace-must-every-push-replace-the-doc), and every heading gets a
new link (PT-052). Any smaller edit is built from Docs API `batchUpdate` requests, of the kinds `WRITER_KINDS` in
[md2gdoc.py](../md2gdoc.py) lists, each placed by UTF-16 indexes that shift after every insert. What a request does to
the layout around it Google documents only in general terms, such as an inserted text's style being "generally" or
"in most cases" that of the text around it (`InsertTextRequest` in the same
[reference](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/request)), never for a given
place, so it is learned by sending it: the live runs saw Google drop the code mark from an insert (B1) and refuse a
delete the model of a gdoc applied ([PD-006](../chadkit/decisions/PD-006-smallest-block-replace.md));
`SEEN_OTHERWISE` in [md2gdoc.py](../md2gdoc.py) lists each request shape Google refused or wrote otherwise than the
model.

The writer's answer is the proof rule, its row in [chadkit/language.md](../chadkit/language.md), each shape it sends
proven by the round-trip record ([tests/roundtrip/record/](../tests/roundtrip/record/)) or a live run
([tests/roundtrip/live/](../tests/roundtrip/live/)). An md edit that needs a shape the rule does not send is written by
its block rewrite where that is proven; else, on an md of rules 2, it is refused, exit 3, nothing written, or with
`avoid_whole_replace` false written by the whole replace (Release B, under Script design); an md of rules 1 takes the
whole replace, an edits-only file refusing it ([features.md](features.md), "Which push writes what"), once its sync
gets past the refusal of its upgrade, which `avoid_whole_replace` true makes but in a run given `--replace`.
[limits.md](limits.md) lists, edit by edit, what is refused and, where that is the cause, the request not yet proven.

A shape no recorded run holds is proven only by a live run: a stage of
[tests/roundtrip/live.py](../tests/roundtrip/live.py) under caps of gdocs and calls to Google, each measurement on two
new gdocs, whose shapes the command `shapes` of [tests/test_docmodel.py](../tests/test_docmodel.py) then writes into
`SHAPES`. PT-059's footer label, one line of the md, was estimated at 5 hours of build, 8 after its plan review; its
build found that a block added at the gdoc's end beside the new label is a write no recorded run proves, and the task
left release 0.2.0 (PLR-20261222-09). Planned again at 20 hours after it (PLR-20261225-02), it was proven by one run,
stage 9, capped at 24 gdocs and 1500 calls, which took 20 and 905: five shapes of the writes right above the heading
label ([chadkit/work/PT-059.md](../chadkit/work/PT-059.md)).

## What is proven (2026-10-21, through the Google Drive connector, same converter as the API)

- Importing `text/markdown` creates a native Doc. Checkboxes (`- [ ]`, `- [x]`), nested items, headings, bold,
  italic, inline code, links, tables, footnotes, rules survive. A raw fenced code block does not; a code run
  does (Push form, below; PT-013).
  Note of 2026-12-23 (PT-086): the round-trip record's raw imports of 2026-12-06, by `files.update`, show otherwise:
  a fence sent as written is a code block in the gdoc, its lines byte for byte in the export, and so are a tilde fence
  and a four-space indented block (CB-001, CB-006, CB-007 raw, [tests/roundtrip/record/](../tests/roundtrip/record/)),
  as in the maintainer's sync of 2026-12-23 (PLR-20261223-01, [docs/examples.md.gdoc.json](examples.md.gdoc.json)).
  Whether the date or the route (the connector then, `files.update` now) made the difference is not measured. An md
  of rules 2 is sent as written, and the code run is rules 1's
  alone (its row in [chadkit/language.md](../chadkit/language.md)); what each feature becomes under each:
  [features.md](features.md), Markdown through Google's converter.
- Exporting as `text/markdown` returns the content, including checkbox state and lines typed or ticked in the Docs
  UI, with deterministic noise (see Normalizer under Script design). A second round trip is stable.
- Text typed in the Docs UI inherits the formatting of the text before it: T-004, typed after a bold line, came
  back as `**T-004 ...**`. Treat inline bold or italic on a task line as noise unless the local side had it.

## End state

What the script is built toward, decided in [PD-002](../chadkit/decisions/PD-002-architecture-direction.md): one
downloadable file that runs on Windows, macOS and Linux under `uv` or plain Python; installable as the command
`md2gdoc`; a per-user config directory holding one profile per Google account and scope, each with its own
client file and token, switched by `--account`, and one settings file, `config.yaml`, for every synced file;
`drive.file` by default and `drive` for existing Docs; the state
file next to the markdown, committed; GitHub Flavored Markdown and then GitHub.com's platform layer as the
flavour, proven by fixtures; prose and `--json` output; no line target for the file. Everything below describes
how far the current state has got; where the two differ, the end state wins and a task closes the gap.

## What is not proven (needs real credentials; PT-004 does these first on a scratch Doc)

1. `files.update` with a `text/markdown` media body replaces a native Doc's content in place and keeps its id and
   link. Google's guide to uploads lists Markdown as an import format for both create and update, and the gdoc project
   relies on it (see [similar.md](similar.md)); still confirm on a scratch Doc. Proven 2026-10-22 by PT-003's probe
   ([chadkit/work/PT-003.md](../chadkit/work/PT-003.md)): same id and link, version 4 to 7.
2. The Drive `version` integer from `files.get` moves on every UI edit, including cosmetic ones, so it is a safe
   but noisy push guard; pair it with an export equality check. Probed 2026-10-22 by PT-004
   ([chadkit/work/PT-004.md](../chadkit/work/PT-004.md)) for API edits: a Docs API `batchUpdate`, style-only or
   `insertText`, moved neither `version` nor `modifiedTime` within about 30 seconds, although it wrote a
   revision; `files.update` moved `version` at once. So a matching `version` does not prove the Doc unchanged,
   and the export comparison cannot be skipped on its word. The UI edit, the case the guard exists for, was read
   by PT-018 the same day: one cosmetic edit in the Docs UI (a bolded phrase) moved `version` from 10 to 15
   within about 100 seconds and to 17 three minutes later, with `modifiedTime` following in two steps, so a UI
   edit does move it, late and by several steps. Settled: `version` is a changed-since signal that may lag, never
   an unchanged proof; the guard compares the export (PT-006), and PT-007 may use a moved `version` only as a
   reason to look sooner.
3. How the Docs UI exports a checkbox nested under a checkbox at deeper levels (one level exported at 6 spaces).
   Settled 2026-10-22 by fixture 08 (PT-004): a child's indent is its parent's content column, 6 under a
   checkbox, 2 under a bullet, 3 under an ordered item, at every depth, and the normalizer's relative levels
   already read it back.

## Google API facts

- Drive API v3, no Docs API needed for whole-document replace:
  `files.create(body={"name": ..., "mimeType": "application/vnd.google-apps.document"}, media_body=<text/markdown>)`,
  `files.update(fileId, media_body=<text/markdown>)`, `files.export(fileId, mimeType="text/markdown")` (10 MB
  limit), `files.get(fileId, fields="id,modifiedTime,headRevisionId,version")`, `revisions.list(fileId)`.
- The real v3 API queries by `name`; the Claude connector queried by `title`. Do not copy connector syntax into code.
- No API names a version. No Docs API request creates a code block; Google's import of a fence does (CB-001 raw). No
  API inserts HTML into an existing Doc. No API ticks a checkbox: the Docs API has no request for its state, and none
  of four Word checkbox forms in a `.docx` imports as a checklist (PT-009).
- The Drive API cannot anchor a comment where a Doc shows it (Google's comments guide; not probed); Docs API
  `insertComment` can, and a `.docx` with anchored comments
  (python-docx 1.2 `add_comment`) converts to a Doc that has them. Drive `comments.list` keeps listing a comment
  whose anchor a push removed; the `.docx` export (`files.export` as `.docx`, `word/comments.xml` plus the range
  marks in `word/document.xml`) and the Docs API's `commentsViewMode` show whether it is still anchored.
- The markdown export cannot tell a pending suggestion from the text: it shows a suggested insertion and a
  suggested style change as accepted and a suggested deletion as kept. `documents.get` marks each with its id under
  a `suggested...` key wherever it sits; deleting a suggested insertion's text in the normal write mode clears that
  suggestion (PT-028).
- Quotas: Drive 325,000 units/min per user; Docs API 60 writes/min per user. Irrelevant at any sync cadence.
- Docs API `batchUpdate` is the only way to edit part of a Doc. It addresses UTF-16 indexes that shift after every
  insert, so it is the expensive path; see "Whole-document replace" below.

## Python

- Single file, PEP 723 inline metadata so `uv run md2gdoc.py ...` installs deps:
  `google-api-python-client`, `google-auth-oauthlib`, `google-auth-httplib2`. [pyproject.toml](../pyproject.toml)
  beside it repeats the three for `uv tool install`, which reads project metadata and not the header, and names
  `md2gdoc:cli` as the command (PD-002, PT-021); the tests import the file directly, never the package.
- Any desktop (PD-002, PT-025): the markdown file is read with universal newlines and written back with each
  line's own line end (`own_lines()`), a new line taking the file's most used one, on every platform; the state
  file is always LF, so a Windows checkout does not rewrite a
  committed file; stdout and stderr are reconfigured to UTF-8 at the entry point, so a diff with non-ASCII text
  prints under any console code page. [.github/workflows/tests.yml](../.github/workflows/tests.yml) runs the tests
  on Ubuntu, macOS and Windows.
- Media body: `googleapiclient.http.MediaIoBaseUpload(io.BytesIO(md.encode()), mimetype="text/markdown")`.
- Import the Google client libraries lazily, inside the auth path, so `tests/` can import the script and run the
  normalizer and merge tests without the libraries installed or any network.

## Script design

- Subcommands: `init` (create the Doc from the markdown file, write the state file), `pull`, `push`, `sync`,
  `status`, `auto`, each with `--dry-run` and `--json` (one object on stdout and nothing on stderr: `exit`, a fixed
  `reason` word, `message` holding the prose, and what the command recorded, [agents.md](agents.md); PT-026).
  `--help` must explain setup, files, and exit codes. Built by PT-006 and PT-007;
  `--account NAME` picks a profile, a folder under the config directory holding that account's client file
  and token, `--scope`, on every command but `auto`, chooses `drive.file` or `drive` at the profile's first login
  and the token remembers it
  (PD-002, PT-020).
- `auto` puts an unattended run on a schedule (PT-051, [chadkit/work/PT-051.md](../chadkit/work/PT-051.md)). `WHEN`
  is the five fields of a crontab line or one of a few English forms, each turned into a crontab line by
  `when_to_cron()`, with no
  library, so the script stays one file; a phrase outside the forms is refused, and so is a step larger than its
  field's range, `*/70` (`cron_sets()`). A day field that begins with
  `*` is a star to cron, `*/2` too, as cronie's and FreeBSD's `entry.c` set the flag on the field's first character
  (`cron_either()`): two day fields that both begin otherwise run when either matches, any other pair when both
  do, and `next_run()` follows that on every platform. On macOS the schedule is a launchd
  agent, one plist per file in `~/Library/LaunchAgents`, its `StartCalendarInterval` one dictionary per combination
  of the values the crontab line's fields list (`cron_dicts()`), so `0 * * * *` is one dictionary; a minute field of
  `*` is refused, so every dictionary names its minute, and so is a line that restricts both day fields:
  `0 0 */2 * 1` because cron needs both to match and a dictionary with `Day` and `Weekday` starts the job on either
  (`launchd.plist(5)`); `0 0 */1 * 1`, whose day of the month is every day, installs.
  The plist is the record of the schedule, found again by its
  label, the same `Label` inside and the variable `MD2GDOC_AUTO_FILE` in its environment (`Scheduler.entry()`), the
  file's path in the file system's own spelling (`auto_path()`); the state file never holds it, since every clone
  reads that. A plist whose `MD2GDOC_AUTO_FILE` names another file, two paths with one label, is refused by the
  install and by `--off`, exit 1 (`_same_file()`). The install writes the new plist beside the old one before the
  old job is unloaded, so a write that fails changes nothing; a replacement that launchd refuses leaves the schedule
  that was there, or none
  (`Scheduler.install()`). `--off` exits 1 and keeps the plist when the job is still loaded 5 seconds after its
  bootout, and unloads a job whose plist is gone (`Scheduler.remove()`). Each of these is tested against a fake
  `launchctl` only. On Linux and
  Windows nothing is installed and the line to add by hand is printed, exit 1. What a schedule runs is
  `auto FILE --run`: `cmd_sync()` in one pass, asking `connect()` for no browser login, so a token that Google
  refuses to refresh ends the run, while Google not reached, as at a wake before the network is up, is one more try
  after 5 seconds and then an exit 1 with its own message, the token kept;
  and writing neither side on a conflict; `log_run()` then appends one JSON line to
  `auto.log` in the profile's folder, which `auto FILE` reads back. The scheduler is an argument of `main()`, as
  the Drive is, so the tests load no job.
- State file next to the markdown (for example `tasks.md.gdoc.json`): Doc id, link, Drive `version` at last sync, the
  normalized snapshot of what the Doc held after the last sync (from which the Doc's changes are read), and the
  normalized text the file held then (`local`, so a converter change in the Doc does not read as a local edit, PT-006).
  Between a sync that marked a conflict and the next that completes it also holds `pending`: the Doc's text of
  that sync in the two forms, and the texts `put_back()` reads (PD-004; True conflict, below).
  It is committed to git, so a clone syncs the same Doc; only the credentials and token stay out (decided 2026-10-21).
  Both texts are stored as the normalizer left them, so the file also holds `rules`, the rules number, raised
  with every change to what the normalizer gives; a state file with a lower number has both normalized again
  when it is read, the lines the file holds today left as they are, and one with a higher number
  than this md2gdoc knows is refused
  (PT-057). The raw texts are not kept, so a line an old rule stripped of what today's keeps still shows as a
  change in the Doc once, a conflict if the file edits it first (one such line in the fixtures,
  [chadkit/work/PT-057.md](../chadkit/work/PT-057.md)). A state of rules 2 holds both texts as read, nothing
  normalized; `init` writes one, and the upgrade turns one of rules 1 into one (Release B, below).
- Normalizer (applied to both sides before any comparison; export noise observed in the fixtures and PT-013's probes,
  all reversible; a fence the text already holds and the inside of a code span are left as they are): strip `**`
  wrapping a heading; unescape `\-`, `\[`, `\]`, `\#`, `\_`, `\<`, `\>`, `\:`, `\*`, `\.`, `\!`, `\$`, `\\` (the last
  three since fixture 14's alerts and math), `\+`, `\~`, `\(` and `\)` (fixture 16, PT-035: the export escapes a
  literal `+` or `~` in prose, each tilde of a literal `~~~`, and a `)` after digits before a space, and it consumes a
  `\(` or `\)` the file holds), `\&` (fixture 18, PT-054: the export escapes an `&` before a letter; the escape
  stays, written `\&`, where dropping it would make a character reference, a name HTML knows or a number, then
  `;`, and the export's `&\#169;` is written `\&#169;`), except an escape that keeps a line from
  becoming a block, which stays where the
  character would make one: a `-`, `+` or `*` followed by a space or the end, `#` marks followed by a space or the
  end, a `>`, an ordered marker of up to nine digits with `.` or `)` before a space, and the rule or fence openers
  `---`, `***`, `___` and `~~~` (the export writes the last `\~\~\~`); so a deliberate escape elsewhere is dropped on
  pull, which can turn text into markup (`\***x***`), and `\+1` or `\#tag` at a line's start is unescaped (fixture 16
  and the `ExportEscapes` tests). The rules are not all reversible: that is what the loss rows in
  [features.md](features.md) record; collapse an autolink `[url](url)` to `url`; make a table delimiter row `| --- |`;
  drop trailing whitespace on every line (hard breaks included); re-indent list items to 4 spaces per level, the level
  read from the item's indent relative to the open items above it (the export indents a child to its parent's content
  column: 2 under a bullet, 3 under an ordered item, 6 under a checkbox; fixture 08); restore the final newline; join
  nothing (soft line breaks are already joined by Docs, which is why the push form sends them as hard breaks). Fold a
  code run back into a fence: two or more consecutive lines that are each one code span, with optional leading
  whitespace outside the span and a hard break (two or more trailing spaces) after every line but the last, become a
  backtick fence whose lines are the spans' text (one pad space stripped from each end when both are present) with
  that leading whitespace kept; a whitespace-only line in the run, first lines included, is a blank code line, and a
  trailing blank line is dropped (the push form adds one to a one-line block, so a lone span is never a run). The
  fence's info string and style are not in the Doc: the n-th run takes the info string of the n-th fenced block in the
  text given when the counts match, else none; a tilde fence comes back as a backtick fence. The text given is,
  for the Doc a command compares with the snapshot, the snapshot itself, and the file of the last sync, `local`,
  where that reading is not the snapshot (`doc_form()`), never the file as it is now, whose edit of a fence would
  make an unchanged Doc read as changed; for the Doc a write is planned against, the text to write, the file in
  `push` and the merge's result in `sync`; for `pull --force`, the file as it is now.
- Push form (applied to the file just before a push, never written back; fixture 05 `.in.md` is the reference):
  a fenced or tilde-fenced block at the left margin (one indented under a list item is sent as it is and loses
  its shape, the `idea` row in [features.md](features.md)) becomes a code run, one line per code line, each
  wrapped in one more backtick than its longest backtick sequence and padded with a space on both ends when it
  starts or ends with a backtick,
  lines joined by hard breaks (two trailing spaces); leading spaces become `&nbsp;` entities and leading tabs
  `&#9;`, both outside the span, since Google's import strips real leading whitespace on a continuation line; a
  blank code line becomes `&nbsp;` with the hard break, and a one-line block gets one appended (it exports as a
  lone-space line, fixture 06). Trailing whitespace inside a code line is lost (the export moves it outside the
  span). A line the Doc would join onto the next (a paragraph line, list item, or continuation line followed by
  another line of the same paragraph or item, a quote's line before another line at the same quote depth or an
  unquoted line that lazily continues it, fixture 14) gets a hard break, so the Doc keeps the file's lines (fixture
  06), except a span-only line before another span-only or blank line, which would read as a code run; a hard break
  the file already had comes back as a soft one. Everything else passes through. Built in [md2gdoc.py](../md2gdoc.py)
  as `push_form()` and `normalize()`, tested by
  [tests/test_normalize.py](../tests/test_normalize.py).
- Two forms (PT-034): the file's form, the normalized file, keeps what Google's import drops (a whole-line HTML
  comment) and the file's own shape of a line the converter rewrites (a blank line before a list, a lazy
  continuation line's indent, a resolved `[-]` box); the Doc's form is the normalized export. The state file holds
  one of each, `local` and `snapshot`, and the two are never compared. A change on one side is carried onto the
  other side's form by `replay()`: the two forms are aligned line by line on each line's text stripped of the
  converter's reshaping (indent, `[-]` shown `[ ]`), so the runs left unpaired are the lines one form alone has, the
  converter's blank, a comment; the hunks between the two texts of the changed side have their edges mapped through
  the paired lines, and an edge inside an unpaired run, or an insertion at its edge, takes the whole run and carries
  its unchanged lines along in the changed side's form, so nothing is lost and the lines right around a change take
  that side's shape; a comment the hunk spans is kept after the hunk's lines, between blank lines. A Doc-only change
  thus leaves the file's form and its comments; a file-only change pushes nothing but the file's hunks, carried
  through `doc_view()`, the file's form without the comments, which would otherwise go to the Doc as paragraphs
  (`init` and the whole replace send `doc_view()` whole). Pinned by fixture 15 (what the converter rewrites), the
  `Forms` and `FileSide` tests (what the file keeps) and the live run in
  [chadkit/work/PT-034/](../chadkit/work/PT-034/), whose paragraph probe shows the import puts an empty paragraph before
  a list that follows a paragraph, so the export's blank line there is a paragraph the edit path can map.
- Merge: three-way in the file's form, base = `local` at the last sync, the file's side = the file, the Doc's side =
  the Doc's changes carried onto that base. Added lines on either side are kept; a line changed on one side only takes
  that change; a checkbox ticked on one side wins over an untouched box. A line deleted on one side and edited on the
  other is a conflict, not a silent delete.
  Lines added at the same place on both sides are all kept, the file's first, since nothing is lost that way; git
  would call that a conflict. A place both sides changed to the same lines, but for how many blank lines stand
  where both have at least one, is one change and takes the file's blank lines (PT-068), since the file's form may
  hold two where the Doc's holds one; a blank line against none is structure and stays a conflict, and so does any
  difference in a place that touches a fenced block. An indented code block is not told from prose there.
  Nothing in the Doc outside the markdown's content needs to survive a push (PD-001).
  Recovery when a merge goes wrong is history on each side: git for the file, Drive version history for the Doc,
  which is what PG-01 rests on. The merge is `merge3()` in [md2gdoc.py](../md2gdoc.py): pure Python on
  `difflib` matching blocks, no `git merge-file` (gdoc-sync's first choice, below), so it runs the same on every
  desktop with nothing installed (PT-007). The file is written only when the merge changed it, and then in
  the file's own form, as `pull` writes it since PT-034. A state of rules 2 merges by `merge_b` instead (Release B,
  below).
- True conflict (same line changed differently on both sides): keep both lines, marked
  `<<<<<<< api-edited` ... `=======` ... `>>>>>>> hand-edited`, written to the file, exit code 2, no push; a file
  is refused with exit 2 while it holds more marker lines than the file that sync read, which `pending` keeps as
  `markers`, or, with no `pending`, than the file of the last sync (`markers_left()`): marker lines a file always
  held are its text. The unattended run, `auto FILE --run`,
  writes no markers: the file and the Doc stay as they are, exit code 2, and the conflict is in its log line.
  A resolved conflict stays resolved (PD-004): the file a conflict sync writes already holds the Doc's changes
  that did not conflict, so the next sync does not merge it from the old base again. The conflict sync keeps the
  base and adds `pending` to the state file: the Doc's text of that moment in the two forms, and per conflict sync
  a pair of texts, the file as that sync read it and what its merge made of it with the file's own lines at each
  marked place. The next sync of a file without markers first gives the file those merged changes wherever it
  holds what it held before them (`put_back()`), which is nothing for a file whose markers were answered and all
  of them for a file restored to what it was; then the pending texts are the base, so what the file holds at a
  marked place, either version or new lines, is the file's change and is pushed, and what the Doc changed since
  is merged with it, a conflict again where the two meet. The state file keeps the old base until a sync
  completes; that sync, a pull or a push drops the key. What `put_back()` gives up is in
  [chadkit/work/PT-070.md](../chadkit/work/PT-070.md), Limits.
- Settled read ([PD-005](../chadkit/decisions/PD-005-one-reader-paired-texts.md), R1): every read of the Doc a
  command acts on is `files.export`, then `documents.get`, then the export again `READ_GAP` seconds after the
  first (`read_doc()`), 2 unless the config file's `read_gap` sets 2 to 60; the two exports must agree byte for
  byte and show the code that `documents.get` holds (`shows_code()`): at least one backtick when `documents.get`
  holds a run in the code font outside a code block, and
  a fenced block for each code block. Else all three are read again, `READ_TRIES`, 5, times at most; when none
  settles and every export agrees with every other, they are taken with a warning, else exit 1. So a command that
  reaches Google waits 2 seconds
  or more, and one that writes the Doc, `push`, `sync` or `init`, 4 or more.
- Push guard: the settled read, normalized, is compared to the snapshot; exit 3 if the content moved. The edit
  path is planned against that read's `documents.get` and carries its revision; before `files.update` one more
  export is read and must equal the settled one, else exit 3 and nothing written (`write_doc()`). The Drive
  `version` is stored and shown but never trusted alone, since a match is not proof ("What is not
  proven", item 2; PT-007 may let it skip the export once PT-018 reads the UI case). `pull` has the mirror guard on
  the file, lifted by `--force`. In each `documents.get` of the settled read, `pull`, `push`, `sync` and `init --doc`
  count the Doc's pending suggestions and stop while there are any (exit 3), since the export cannot tell a
  suggestion from the text and a whole replace would drop them (PT-028, PT-029); without the Docs API, or for a
  profile Google shows no suggestions to, they warn and go on, a push then replacing the Doc over any. Skip the push
  when the file's normalized text is what the last sync sent, so no empty revisions, and when it differs only in
  what no Doc holds, a closed fence's language or spelling at the margin (`doc_holds()`, `nothing_to_push`); a
  fence's spelling changed together with a word still replaces the whole Doc, a known gap pinned in
  [tests/test_release_a.py](../tests/test_release_a.py). Do not use `revisionId` as the
  guard (see [similar.md](similar.md)); the edit path sends it as the batch's write control, read seconds before,
  so a Doc that moved in between is refused.
- After a successful push, take one more settled read and store the new `version` and snapshot; when that read does
  not settle, the state file is not written and the next sync reads both sides as changed and merges them. In
  `sync` the guard is the push guard's: a Doc that changed since the settled read refuses the
  push with exit 3, and the merge already written to the file waits for the next run. The `version` is not
  consulted, since a UI edit moves it late (item 2). The converter's own difference between the two stored texts
  (the blank line before a list, [features.md](features.md)) never reads as a conflict, since the two forms are
  never compared (above); before PT-034 the shortcut was to take the changed side whole, which wrote the Doc's form over
  the file. The whole replace sends the file's form, not the Doc's (PT-037): the Doc's form carries the converter's
  reshaping, a loose list's blank after every item, which an import reads back as the same loose list, so a Doc once
  loose stayed loose and every later push of it was a replace (`structure`, the indented empty paragraph the import
  writes between loose items).
- Footer (PT-031, PT-034, PT-047, PT-059): at the end of both sides, the heading
  `## Read-only Footer - DO NOT EDIT BELOW`, a Heading 2 in the Doc, each side keeping a level 1 to 5 a person gives
  it (before PT-059 the paragraph `Read-only Footer For Sync`, still read, and made the heading at that side's next
  write for an edit, except right under a code block in the Doc, where a heading would stop a later delete of the block,
  `_code_last`; a state of rules 1 keeps it on both sides, `rules_1_label`; every whole replace sends the old label
  and makes it the heading by requests after, since Google's import lays out a heading after a code block otherwise,
  `sent_label`, `label_plan`), then a `*` bullet list of three items, since two prose lines in a row are one paragraph
  with soft breaks, which sends the edit path to the whole replace; the label keeps the list apart from a list that
  ends the body (PLR-20261112-01), and `*`
  is how a bullet the edit path creates exports ([PT-009.md](../chadkit/work/PT-009.md), f); the items:
  `md2gdoc sync last change: <date time>` in the machine's zone,
  the file's path from the repository root (the folder holding `.git` above it, else the path as given) as a code
  span, so a `_` in it is never italics, and the Doc's link. Split off both sides before the compare and the merge,
  written after: the file's at every write of the file, with a new time when a body changed; the Doc's only when
  the Doc is written for a change it would show, never for the footer alone, since a Doc-only change, a comment-only
  edit or an attached Doc would then write the Doc, by the whole replace where a line forces it (rules 1), with the
  comments that costs. A footer is recognized by one rule (PD-005, R8; `split_footer()`, `_footer_at()`): the label on a
  line of its own and three `*`, `-` or `+` items under it, the first opening with the mark, in two cases only. Its link
  is this Doc's own: then wherever it stands, the last such. Or it is a paragraph and a list at the margin, outside
  code and outside an HTML comment (`_code_lines()`), the third item holding a link, with nothing under it but list
  items right under its list: again the last such. Any other text of that shape is body: three bare paragraphs as
  written before PT-047, the old label's words as a heading, a copy with another Doc's link in the middle of the
  file, one in
  a fenced block. A line a tool appends after the footer (`chadkit task add` appends to the file) is
  body, and the footer moves back to the end at the next write; a footer line edited past recognition is body too,
  and a fresh footer follows it. `init` writes the file as it was with the footer appended, and gives the Doc its
  footer by edits after the create; the attach writes the file's only, and the Doc gets one with its first push for
  a change. The three paragraphs from before PT-047 were converted by one whole replace (`list`) until release A
  (PD-005); they are now text on both sides. `--no-footer` on a writing
  command sets `footer: false` in the state file once the run ends without a refusal; the file loses its
  footer at its next write, the Doc at its next write for a change. On a state of rules 2 the footer taken away is a
  block of its own (PD-006); while its rewrite is refused, the rest of the change is written, the Doc's footer is left
  as it is, and every later push warns and tries again (`_planned`).

- File group (PT-044, [PD-003](../chadkit/decisions/PD-003-file-group-one-joined-text.md)): several files for one Doc,
  named at `init FILE MORE...`. The state file is the lead file's alone and lists the others under `files`, each by
  its path from the lead file's folder; one without `files` is a group of one and takes none of this path.
  `read_group` gives every command the joined text in place of the file: each file's text without its footer, the lead
  file's first, then each other file's under its file mark, the paragraph `md2gdoc file: ` and the listed path as a
  code span, blank lines around it, and one footer when every file has one. The joined text is never kept on disk: the
  snapshot, `local`, the merge, the two forms and the push work on it as on one file, so there is one merge base and
  one place a conflict stops. `write_group` splits what a command would write at the marks, before the first write,
  and writes each file whose text differs from its part, the footer carrying that file's own path; a file whose text
  did not change keeps its bytes and its footer's time. The blank lines beside a mark are the mark's, so a file after
  the lead file comes back without leading blank lines. The Doc is where a reader can change a mark, so `pull`, `sync`
  and `init --doc` compare the Doc's marks with the snapshot's (`marks_held`; with the files named, for `init --doc`)
  and refuse on a difference, exit 3, before anything is written; comparing with the snapshot and not with `files` is
  what lets an edit of `files` add or remove a file, the next push carrying the mark as a local change. A mark is read
  with or without its span, which a Doc may lose, and the file side writes the span again. The compare is of the
  marks' names in order: one deleted, renamed, doubled or put in another order refuses; one moved up or down between
  its neighbours reads the same as text typed beside it, so the lines it passed go to the file on its other side.
  `split_held` then checks, before `pull` or `sync` writes, that the text to write splits at the marks `files` lists,
  which it does not when `files` was edited and the Doc has not seen it (a pull) or the Doc changed inside a file
  taken out (a sync): a refusal, exit 3, in a dry run too. `read_group` checks `files` as `init` checks its arguments,
  since a person edits it: an entry named twice, the lead file's own, one with a backtick or a state file of its own
  stops the command. A command naming a file with no state file looks for a state file listing it, in the file's
  folder and, inside a repository, the folders above through the root (`lead_of`), and names the lead file in place of
  telling the user to run `init`, which would make a second Doc writing the same file; `init` refuses such a file too.
  The lead file has no mark, so text typed at the top of the Doc is its own and never a refusal. A file cannot be
  joined when its text would pass for a mark or swallow the next one: a line starting with the mark's words as written,
  or indented, or with a character written as an entity, or once the normalizer drops an escape, fenced or not; or
  a fenced block, opened up to three spaces in, or an HTML comment it opens and never closes. This is the *join
  check*, and each case is measured against Google's import in [chadkit/work/PT-045.md](../chadkit/work/PT-045.md).
  The command names the file and writes nothing. Behind it, a push that comes back with marks the group does not
  have says so, since a line the check did not foresee would refuse the next sync. The files are
  written one after another: a failure between
  two writes leaves the state file as it was, and the next sync should read the written files as local changes; no
  test stops a write halfway. Run against Google on a scratch Doc
  ([chadkit/work/PT-044/live.out.txt](../chadkit/work/PT-044/live.out.txt)): the mark comes back from the export as
  sent, through the edit path and a whole replace, and fixture 17 pins it after seven kinds of
  block; a mark that took a heading's style is no mark, since `marks()`
  reads lines that start with the mark's words, and refuses as missing, seen once
  ([chadkit/work/PT-044/live-first.out.txt](../chadkit/work/PT-044/live-first.out.txt), step 5;
  [chadkit/work/PT-044.md](../chadkit/work/PT-044.md)).

- The *write path* (PT-009): `write_doc` reads the document JSON and `plan_edits` maps its paragraphs to the lines
  of the Doc's normalized export, one to one, an empty paragraph to a blank line except the blank the export writes
  on each side of a heading, which no paragraph holds, an image's definition after the last line, set aside, and
  the empty paragraph after a table that ends the Doc; every pair must agree on kind, level and plain text, else
  the whole replace. The lines are then diffed against the file's and each hunk becomes requests, the hunks taken
  from the end of the Doc backwards so no index moves under a later one: a changed line is the smallest text change
  inside its paragraph (so a comment on an untouched word stays), then the paragraph's style or bullet fixed, then
  every text style reset and the line's spans set again, in that order since a named style set after the spans
  clears them ([probe 4](../chadkit/work/PT-052/probe-4-fresh-styles.out.txt), PT-052); new lines go in after the
  paragraph before them (before
  the first), inherit the style and bullet of the paragraph at that point, which before the first paragraph is the
  line put in just before (PT-056), and are reset and fixed the same way, a list item only where it
  inherits a bullet of its kind and level, or fresh from a preset, a checkbox or a `*` bullet (PT-047), the
  inherited bullet of another list removed first where a paragraph of the new lines comes before it, and with it
  the indent a nested item leaves; a run of new items with no item on either side, numbered or nested, goes in as
  one fresh list, its lines led by a tab per level and one bullet request over them, which reads the tabs as levels
  (PT-052); a list the hunks cannot change line by line is written again whole the same way, the *list rewrite*,
  where the paragraph on each side is unchanged and the new list is one a preset makes
  ([features.md](features.md), "Which push writes what"); deleted lines go in one range, the
  last through the newline
  before it. A table, and a paragraph the mapping refuses, code, a quote, a rule, an image, is a sealed block:
  it holds one place in the list of paragraphs against one run of such lines in the text, no request is planned
  inside it or against its edge, a change the diff could place either side of a blank line goes on the side away
  from the block, the two sides must count as many blocks, and a block whose lines differ is the whole replace (PT-055,
  [probe 1](../chadkit/work/PT-055/probe-1-blocks.out.txt)). A file whose state says `edits_only` takes the
  whole replace only in a run given `--replace`: `write_doc`
  raises and the
  command refuses, exit 3 (PT-052), because a heading's id, and so its link, survives every edit and no replace
  ([probe 1](../chadkit/work/PT-052/probe-1-headings-nesting.out.txt)). The batch carries `requiredRevisionId`
  from the read, so a Doc that moved in between is refused (exit
  3). The replace path reads the comments first (`documents.get` with comments), replaces, then re-inserts each at
  its text, preferring the same offset of the paragraph that held it. The replace's reasons are the words in
  [features.md](features.md), "Which push writes what"; `--json` carries them ([agents.md](agents.md)). Measured on the
  fixtures' Docs
  and a live run, [chadkit/work/PT-009.md](../chadkit/work/PT-009.md), "The build".
- Config file: `config.yaml` in the config directory, written with every option and its default at the start of the
  first `init`, `pull`, `push` or `sync` without `--dry-run`, before the command runs (`status`, `auto` and a dry run
  only read it), and read by the script itself
  (`configure()`, `read_config()`): `account`, `scope`, `footer`, `edits_only`, `read_gap` and `tick`. A flag of the
  run comes first, then `$MD2GDOC_ACCOUNT`, then the state file's own key, then the config file, then the default; a
  line it cannot read is a warning and the default stands
  ([PD-005](../chadkit/decisions/PD-005-one-reader-paired-texts.md), "The config file";
  [tests/test_writer.py](../tests/test_writer.py), `Config`).
- Release B ([PD-005](../chadkit/decisions/PD-005-one-reader-paired-texts.md)), switched on (`TAKE_OVER`) since
  2026-12-09: a state of
  rules 2 is read by one reader of markdown, the Doc's change carried into the file's own lines (`carry_checked()`),
  both sides merged by `merge_b()`, and the file's change written by R6's writer (`plan_b()`, `push_b()`), which
  sends only request shapes the round-trip record or the live run proves, place and all (`proven_strictly()`; PD-006's
  looser rule, rejected 2026-12-17, stays off behind `PROOF_RULE`); a change it cannot write in place, its
  reasons in `WHOLE`, goes to the block layer of [PD-006](../chadkit/decisions/PD-006-smallest-block-replace.md)
  (`plan_blocks()`, `_rewrite_block()`), which rewrites the smallest block that holds it, else refuses, exit 3,
  nothing written on either side (`_refused_block()`); a rewrite is sent where `proven()` holds every request shape it
  needs, those of stages 4 to 7 of the live run admitted by one rule (`stage_rule()` in
  [tests/test_docmodel.py](../tests/test_docmodel.py); [PT-066](../chadkit/work/PT-066.md), plan step 6), and
  keeps the Doc's code blocks, their lines written between their two marks (`_rewrite_around_code()`), since Google
  drops the code mark from an insert; a flat list's changed items are rewritten inside their list
  (`_rewrite_items()`), and a colour a person set is put back (`_put_colors()`), a code
  span's green in place too (`_span_colors()`); every batch, in place or a rewrite, passes one check
  before it is sent, which refuses it where it would lose or spread formatting a person set
  (`checked()`, `_formatting_lost()`); a new code block, rule or quote right after a plain paragraph of one line, its
  lines of `LITERAL_CHARS` alone, is written as its lines in plain text, the literal form (`_new_literal()`), and read
  back as its block where `local` holds it (`_literal_at()`); a new code block, rule or quote elsewhere, a changed
  code language, or a rewrite of a block holding a nested list, a table, a rule or a quote is refused, but for a table
  made between two plain paragraphs (`_new_table()`) or deleted whole (`_delete_whole()`).
  The whole replace (`_replace_b()`) is a run given `--replace`, or, where `avoid_whole_replace` is false, a change
  that would be refused (`replace_instead()`), said.
  The file's body and its footer are read apart (`_read_apart()`). In a whole write of a file of rules 2, where the
  body ends in a code block or an HTML block nothing closes, the text sent to Google gets the line that closes it
  (`closed()`, `to_send()`), and the file never does.
  `init` makes a state of rules 2 (`_init_b()`, `_attach_b()`).
  A state of rules 1 is upgraded (`_taking_over()`): one announced whole replace from the file as written
  (`to_send()`), the comments carried over, and the state becomes rules 2. A `sync` or `push`, `auto FILE --run`
  included, whose settled read finds the gdoc as its snapshot makes it at once, the paths above not run, so the md is
  written in its footer alone (`_at_once()`; PT-085). Where the gdoc changed, or the upgrade would decline (an
  edits-only file, the Docs API off, a pending suggestion, one more export other than the read), the paths above run
  first, the run printing the diff of the md where they write it again in their form (`_rewritten()`), and the
  upgrade follows a run of them that ends at exit 0 with both sides in sync (`_take_over()`). Where
  `avoid_whole_replace` is true, the default, a run not given `--replace` is refused before either, exit 3, nothing
  written, reason `refused_upgrade`, the state file as it was, but with the Docs API off, which the paths above
  sync as before, or with conflict markers left, which they refuse (`_unasked()`; PT-089, `UpgradeAsked`).
  `pull`, `status`, a
  dry run, a conflict or a refusal leave rules 1. The upgrade marks the state with `taking_over` before it writes
  the Doc, so a run cut short is finished by the next `sync`, or stops with exit 3 where the Doc may have changed
  since, the way out `sync --replace`; `pull` refuses meanwhile (`TakeOverCutShort`). With the Docs API off, `init`
  makes a state of rules 1. Proven offline in
  [tests/test_release_b.py](../tests/test_release_b.py) (`TakeOver`, `SwitchedOn`) and
  [tests/test_writer.py](../tests/test_writer.py) (`AsUsersRunIt`), while release A's tests run with the switch off;
  measured on Google by the live run, [tests/roundtrip/live/README.md](../tests/roundtrip/live/README.md), the
  upgrade in its item M6.

## Whole-document replace: must every push replace the Doc?

Not necessarily, but the alternative is costly. Options, in order of effort:

a. Whole replace via `files.update` (recommended for v1): one call, deterministic. Side effects: comments and
   suggestions anchored in the Doc are orphaned on the next push (listed, their anchors gone), manual formatting in
   the Doc is lost, and version history gains one unnamed revision per push (skipping no-op pushes limits this).
b. The edit path, Docs API `batchUpdate`: read the document JSON, map paragraphs to markdown lines, delete and
   insert only the changed paragraphs, re-apply the checkbox bullet (a box, never a tick). Untouched paragraphs keep
   their comments.
   Measured 2026-10-26 ([chadkit/work/PT-009.md](../chadkit/work/PT-009.md)): the Docs API cannot set a checkbox's
   state, so b cannot tick a box and needs a for that; text, headings, lists, links, code, tables, quotes and images
   it can edit, some with a fix-up request; comments on untouched text stay anchored where a replaces them with
   orphans. Expect several days of work and index arithmetic bugs.
c. Both: b for small diffs, a when the diff is large or b fails. Needs b first. Built 2026-10-26 (PT-009, the
   *write path* under Script design): b for a diff of prose, headings, blank lines and list items, nested ones
   since PT-052, a for
   the rest; which change goes which way, with the `why` word each, is the table "Which push writes what" in
   [features.md](features.md), kept there alone so the lists do not drift. Before each a the comments
   are read, after it each is written again at its text with its replies, and the orphan deleted. Measured on two
   comments ([chadkit/work/PT-009.md](../chadkit/work/PT-009.md), probe 14b and the live proof): the carried thread
   is authored by the token's user with the original author named in its body, and a comment on text the push
   changed has no place.
d. The *docx carrier*: send a `.docx` through `files.update` instead of markdown, gdoc-sync's path
   ([similar.md](similar.md)). Measured 2026-10-26 ([chadkit/work/PT-009.md](../chadkit/work/PT-009.md), probes 11, 12
   and 14) on one comment and one red word: the export's `.docx` carries both with their ranges, and sent back edited
   both survive; but the import turns the checklist into plain bullets even when the export goes back unchanged, adds
   a copy of the comment per trip (7 after 6), and makes no checklist from any of four Word checkbox forms (U+2610 or
   U+2611 level text, MS Gothic, Wingdings F0A8, a `w14:checkbox` control). Rejected: the duplicates alone rule it
   out.

## Borrowed pieces and what the tool review settled

- From benstein/md2gdoc (PT-017, [similar.md](similar.md)): *account profiles*, `--account NAME`, which PD-002
  widens to a client file and token per profile under the config directory; setup steps printed by the script
  itself when the client file is missing; `supportsAllDrives=True` on the create so a folder on a shared drive
  works; the config directory `~/.config/md2gdoc/` itself (PT-020). The command name `md2gdoc` is shared with
  that tool by decision (PD-002).

- In-place update is proven in the wild: gdoc ships `files.update` with a `text/markdown` body on the same Doc id
  (`gdoc/api/drive.py:176-200`) and its 20-star user base depends on the link surviving. Item 1 under "What is not
  proven" drops from a design risk to a confirmation step on the first scratch run.
- `revisionId` is the wrong change signal: two projects found this independently. gdoc-sync rejects it because
  Google issues new ids without content changes and uses a text fingerprint instead; gdoc uses the Drive `version`
  integer and still records false conflicts when someone only touches formatting in the UI. The push guard
  therefore compares a settled read with the snapshot every time; `version` is only shown; only a real
  content change aborts the push. `revisionId` is not stored at all; the edit path reads it and sends it back
  within one command (PT-009).
- None of the three does checkboxes, so there is nothing to fork. Build, borrowing three pieces:
  gdoc-sync `src/gdoc_sync/merge.py` (diff3 via `git merge-file`, else pure-Python diff3, no Google deps),
  md-gdoc `src/md_gdoc/unescape.py` `clean()` (the escape list), gdoc `gdoc/api/drive.py` `update_doc_content`
  and `export_doc` (the two Drive calls with `fields="version"`).
- Keep `drive.file`; all three take full Drive access, which is the main reason not to adopt any of them as is.
