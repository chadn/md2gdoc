# The live measurement of release B

What Google Docs answered to the items of the list of what a live run must measure next (PT-066, step 3 of the plan in
[chadkit/work/PT-066.md](../../../chadkit/work/PT-066.md)), sent by [live.py](../live.py). It holds what was observed,
never what should happen, and decides no rule: what the answers mean for
[PD-005](../../../chadkit/decisions/PD-005-one-reader-paired-texts.md) and for md2gdoc's `SHAPES`, `CODE_LANGUAGE`
and `KEPT_CHARACTERS` is the next stage's to say.

## How it was made

- **A measurement** is one new Doc made by `files.create` of a file, its settled read, then a chain of steps, each a
  `batchUpdate` and the settled read after it, as in [the write-side pilot](../pilot/README.md), whose reads, steps
  and masks [live.py](../live.py) takes by import. A file is a case of [cases.py](../cases.py) or the item's own.
- **The product's own run**, from stage 2: the Doc made by `files.create` of the file (or by md2gdoc's own `init`),
  the file put in a temporary folder outside the repository with a state file of rules 2 made from the settled read,
  then md2gdoc's own commands run in the recorder's process with `TAKE_OVER` on for the run only: the edit made in the
  file and `sync`; a second `sync`, which must say in sync and send nothing; a word changed in the Doc by the API and
  `sync`, which must carry it. Each step keeps the command's exit and printed lines, every write it sent with
  Google's answer, the way it took, the file, the state file and the settled read after it, and the closing check's
  verdict. Its config directory is a temporary one holding a copy of the profile's token: md2gdoc never wrote the
  real one. Where the model of a Doc can sync the same first edit offline, as 
  [tests/test_writer.py](../../test_writer.py)'s `Record` and
  fuzz do, its way and its result are beside the run's. In W7 the recorder's own API edit stands for a person typing,
  sent once between md2gdoc's settled read and its batch, or right after it, and kept among what the command sent.
- **Twice.** Each measurement is made on two Docs, runs A and B, compared byte for byte once the ids are masked; a
  third run C only where the two differ. M5's first slice is one run each, as the list asks. From stage 3 a list of
  comments is compared in the order of its words, since Google returns it in no fixed order, and a measurement that
  met an HTTP 5xx or no answer was made once more on new Docs.
- **Stage 3** sends the request shapes the writer had not sent before: M1 to M3, C4, W2 to W9 and W11, and W1 (d)
  and (e), by the recorder's own batches, with W7's first two by md2gdoc's own sync. Under a measurement whose edit
  stands for a file, whether md2gdoc reads the export after it as that file.
- **Stage 4**, PT-066's plan step 5, measures PD-006's block rewrite: B1 to B5, B7 and B8. Its batches are the ones
  md2gdoc plans with the guard of the block rewrite (`md2gdoc.BLOCK_GUARD`) switched off in the recorder's process
  for the run alone: in four of B1's measurements by md2gdoc's own `sync`, the closing check's verdict and a second
  sync that must be quiet beside it, the read after that sync left out where it sent nothing; in the rest by the
  recorder's own batch (`block_writer`), whose closing check is md2gdoc's computed on the read after it. B3's and
  B4's rewrites are made to rewrite a block (`force`) where md2gdoc writes the edit in place: batches no user's run
  sends for those edits. Each measurement keeps the request shapes its batches held that md2gdoc's `SHAPES` did not
  prove when they were sent; the last section counts them over the stage.
  It ran under caps of 150 gdocs and 1,000 calls to Google, every try of every call counted in a ledger kept
  outside the repository, which lists each gdoc made, when, when it was trashed, and a Drive get of it afterwards
  that found it in the trash; the recorder's ledger and pacing were kept beside it, md2gdoc's config directory read
  for the token alone.
- **Stage 5**, PT-066's plan step 6's remainder, under the same caps and a ledger of its own: E1 to E4. E1 sends
  md2gdoc's own batches for the recorded md edits it refuses for their request shapes alone, picked by
  [live6_select.py](../../../chadkit/work/PT-066/live6_select.py) so the fewest steps hold the shapes of the most of
  those edits. A gdoc of E1 is made from one case's file, or from several joined by a blank line, and its steps are the
  picked edits one after another, each planned on the gdoc as read and on the file as the steps Google applied left it.
  *In place* is `plan_b`'s batch, sent whether or not its shapes are proven; *block rewrite* is the rewrite's with its
  guard off; either may be what md2gdoc sends once its shapes are admitted, the batch in place first. E2 and E4 are
  requests written by hand; E3 is Google's import of the file each gdoc of E2 ends at, against what the requests left.
  In E4 a step that stands for a person's edit is a Docs API request all the same. One stored verdict is not the
  run's own: the closing check of `E4 a literal before the footer`, `literal`, was made again from the stored export
  after this script was mended to read a literal as its block, as md2gdoc's push does; the run had written failed, it
  is now passed. The model has since been fixed to these answers (PT-066 plan step 6's remainder): when the run was
  made it raised on `nested`, `loose`, `quotes` and `numbered inside a bullet` of E2, applied the batch Google refused
  (`CB-001 F12, in place`) and wrote each `=` of HD-002 F05's line escaped; every other step it gave as Google did.
- **Stage 6**, the third live run, under the same caps and a ledger of its own: F1 to F3, md2gdoc's own `sync` in
  every measurement, each batch as a whole against the model of a gdoc. F1's edits were picked by
  [live7_select.py](../../../chadkit/work/PT-066/live7_select.py): of the recorded md edits md2gdoc refused before the
  second live run's shapes were admitted and writes since, one for each distinct sequence of request shapes, and one
  `sync` sends up to sixteen of them, each in another case's part of the file. In F2 a person's formatting is a batch
  of Docs API requests, made before the first edit. In F3 alone the guard of the block rewrite is off. The gdoc
  before and after each `sync` is what md2gdoc's own settled reads of that command gave, `documents.get` between two
  equal exports, so no read of the recorder's stands beside it; the second `sync` reads it once more, and *the gdoc as
  last read* says it had the same revision and export. After a refusal the md is put back as it was before the second
  `sync`. *Every field the same* compares each paragraph style, bullet, list, table and text style field and the
  export; a row's and a cell's own style and the number format of a list the batch made, for which the model holds no
  rule, are left out, but a table the batch left has its rows' and cells' styles compared with those before.
- **The requests** are those the list words; where it leaves a choice, the requests md2gdoc's writer plans
  (`plan_b`, on the Doc as read, with no guard of `SHAPES`), and the step's own words say so. A step that names
  only where the batch before it was refused is not sent where that batch was applied.
- **The files.** One file an item, `item-ID.json`, in the packed form of [store.py](../store.py), masked as the
  pilot's: no document id, revision id, name or address. [\_status.json](_status.json) holds the count of Docs; the
  ledger that stops a run at the ceiling of 700 Docs for every stage, or at the stage's limit, was kept outside
  the repository with the ids of the Docs not yet trashed.
- **The model.** Under each step, what the model of a Doc of
  [tests/test_docmodel.py](../../test_docmodel.py) makes of the same batch on the Doc read before it, and under each
  import what its import makes of the file: computed from the files, not observed.
- **The checks.** [tests/test_live.py](../../test_live.py) holds, with no network: every file parses and is whole;
  `agree` computed again; no id or address in the folder; this file written again from the item files by the
  `readme` command; the recorder run against the pilot's fake of Google; and a product run refused before it starts
  where its config directory would be the real one.

Under each step: Google's answer, then the lines the step changed, `-` before a line as it was and `+` as it is, of
the export and of the Doc's paragraphs as the pilot's README shows them. Run A is shown.

## What was measured

283 measurements over 48 items, 248 of them each on two Docs and 35 on one. The two runs agree byte for byte in 245 of
the 248. 556 Docs were created, of the ceiling of 700, and every one was trashed as its run ended; at the end Drive
listed none under this script's name outside the trash.

| Item | What | Measurements | Runs agree | Docs |
| --- | --- | --- | --- | --- |
| D4 | a code block's language Google names | 1 | 1 | 2 |
| D2 | characters no case shows Google keeping | 2 | 2 | 4 |
| D5 | new bullet lists | 5 | 5 | 10 |
| D7 | a loose list's empty line when items around it are deleted | 2 | 2 | 4 |
| D8 | a blank line between a bullet item and a box item | 5 | 5 | 10 |
| C1 | a code block written line by line | 4 | 4 | 8 |
| C2 | a style on a paragraph's last word | 2 | 2 | 4 |
| C3 | words changed at the end of an item, a box, a heading, a quote and a cell | 5 | 5 | 10 |
| C5 | the untick of a real tick by R6's pair | 4 | 4 | 8 |
| C6 | a link beside a link, and a link's address changed | 2 | 2 | 4 |
| M7 | the config file | 2 | 2 | 4 |
| M8 | the footer by the writer's requests on a live id | 2 | 2 | 6 |
| M6 | the take-over of a Doc release 0.1.0's rules made | 4 | 1 | 15 |
| D3 | front matter | 6 | 6 | 12 |
| W10 | a tick in the file against a word in the Doc | 3 | 3 | 6 |
| D8b | a blank line between a bullet item and a box item, added and taken out | 10 | 10 | 20 |
| D1 | white space the reading folds, and the classes of an insert | 5 | 5 | 10 |
| D6 | white space first or last in a unit | 3 | 3 | 6 |
| M4 | the fuzz's rows on Docs Google imported | 15 | 15 | 33 |
| M5 | the record's tool layer through the writer, a first slice | 18 | one run each | 18 |
| M1 | the writer's request combinations never sent in one batch | 20 | 20 | 40 |
| M3 | the model's text style rules | 5 | 5 | 10 |
| C4 | a heading made, a new box list and two new paragraphs beside a block or the body's end | 5 | 5 | 14 |
| M2 | a word changed where the model's export differs from Google's | 6 | 6 | 12 |
| W11 | styles taken off | 10 | 10 | 20 |
| W3 | nesting, a new item at another depth, a nested untick, a bullet made a box | 10 | 10 | 20 |
| W4 | numbered lists | 12 | 12 | 24 |
| W5 | tables | 10 | 10 | 20 |
| W2 | new units beside blocks, a unit first, a block deleted, the last paragraph, the footer | 12 | 12 | 24 |
| W9 | an unticked item's later life | 2 | 2 | 4 |
| W6 | the literal form of a code block, rule and quote | 8 | 8 | 22 |
| W8 | footnotes, an image line, hard breaks | 7 | 7 | 14 |
| W7 | a hand edit beside md2gdoc's batch | 4 | 4 | 8 |
| W1 | a ticked item split, and a named range over one | 2 | 2 | 5 |
| B1 | the block rewrite as md2gdoc plans it | 15 | 15 | 30 |
| B2 | the resets and the off styles | 2 | 2 | 4 |
| B3 | a heading's bold | 2 | 2 | 4 |
| B4 | ranges ending at the body's last index | 1 | 1 | 2 |
| B5 | nesting by leading tabs | 2 | 2 | 4 |
| B7 | a footer after a code block, imported | 1 | 1 | 2 |
| B8 | each rewritten block's md imported by Google | 14 | one run each | 14 |
| E1 | the refused md edits' batches, as md2gdoc plans them | 10 | 10 | 22 |
| E2 | recipes no batch exists for, by hand | 3 | 3 | 6 |
| E3 | each recipe's md imported by Google | 3 | one run each | 3 |
| E4 | the literal form: beside it, in it, other marks, before the footer | 3 | 3 | 6 |
| F1 | the md edits newly written, by md2gdoc's own sync | 9 | 9 | 18 |
| F2 | an edit of a gdoc a person formatted by hand | 4 | 4 | 8 |
| F3 | the green of a code span at a paragraph's end | 1 | 1 | 2 |

Not measured, and why:

- A changed code language (PT-066 plan step 6's remainder): nothing was sent, since no request of the Docs API could set
  it. The API's own description of itself (https://docs.googleapis.com/$discovery/rest?version=v1, revision 20261209,
  read 2026-12-14) lists 53 requests of `documents.batchUpdate`, as its reference does
  (https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/request), and no request, style or
  element in it has a field for a code block or a programming language.
- Not measured in stage 6, for the cap of calls: 18 of the 99 distinct batches of the newly written edits, each of which
  needs a gdoc of its one case, since another case beside it changes its batch (`live7_select.py` prints them: CB-507
  F03, F05, F06, F07 and F15, LI-512 F05 and F36, and one edit each of CB-007, CB-016, CB-024, CB-032, CB-144, CB-508,
  CB-509, CS-003, EN-001, ST-002 and TB-001); the picks stage 5 left; formatting typed or set in a browser.
- Not measured in stage 5: 33 of the picks that would each unblock one refused edit, or two, left for the cap of calls
  (`live6_select.py --after 2000` prints those left); one gdoc of eight picks was measured on both its Docs and lost,
  the run being stopped between its end and the writing of its file, and three of its picks were not made again (BQ-001
  F37, CB-303 F03, FT-001 F07); three of the six shapes `SHAPES` holds from batches by hand or forced alone, since no
  recorded md edit's batch sends them (U+000B put in at a paragraph's end, `bold` off over a heading's words, RESET_TEXT
  over styled paragraphs), while LK-559 F01's batch sends the other three; a list made numbered with its bullets taken
  off first, over a whole list and by hand (LI-002 F07's rewrite does so); a ticked box, an HTML block, a rule and front
  matter, which no request makes; a person's edits typed in a browser.
- Not measured in stage 4, which is partial: a table made and deleted, a loose list and a quote by indent (B6), since
  the block rewrite refuses each, so there is no batch to send; a nested list rebuilt by the block rewrite, which it
  refuses too (B5 sent the nesting requests by hand); a hard break as md2gdoc would plan it, since the block rewrite
  refuses one (B1's PA-001 is a recipe by hand, with no closing check); a code block with a language, which it refuses;
  the about 50 request shapes of M1 one by one, of which only those B1's batches hold were sent; and of the record's
  refused md edits those whose shapes B1's 14 edits do not hold, a choice made before the run, which used 60 of its 150
  gdocs and 803 of its 1,000 calls.
- Not in any stage so far: W1 (a) to (c), each a step by a person's hand; the rest of M4 and M5, since the sample of
  stage 2a agreed with the offline model in all 33 it measured; and of M5 every case and edit but that first slice.
- Left out of stage 3's items: W8's `insertInlineImage` of an address Google cannot download, since Google would fetch
  an outside address, and W8's image alt text changed, since no request of the Docs API sets an image's description; M1
  (i) on PA-001, a paragraph moved to the Doc's end or start, which md2gdoc's plan_b writes by the whole replace (W2:
  the Doc's last paragraph deleted, or a unit first in the Doc), so it holds no request combination to send: TL-001
  stands in its place.
- M4 and M5 are samples by the maintainer's word for stage 2a: M4 one generated file for each row of the fuzz but
  `a new footnote or image`, whose edit puts in the file an image of an outside address, which Google's import would
  fetch; M5 the edits F01 and F03 alone, and of IM-001 none, since the record holds no file edit F01 or F03 of it.
- With a hand step by a person, in any stage: W1 (a) to (c), a box ticked or unticked by hand; in W7 the recorder's own
  API edit stood for the person typing.

## D4: a code block's language Google names

Asked: A file of one fenced block for each of 40 info strings the record does not hold, imported. Read back: the
export's info string of each.

Measured: 1 measurement, each on two Docs; the two runs agree in all 1. The file is [item-D4.json](item-D4.json).

Gathered from the file:

- Run A: 40 fenced blocks in the export for 40 in the file. An info string on the opening fence for 2: `dart` gave
  `dart`, `protobuf` gave `proto`. None for the other 38: `perl`, `r`, `lua`, `haskell`, `elixir`, `clojure`, `julia`,
  `matlab`, `ocaml`, `erlang`, `fsharp`, `groovy`, `objc`, `vb`, `scheme`, `lisp`, `fortran`, `cobol`, `pascal`,
  `delphi`, `asm`, `verilog`, `vhdl`, `latex`, `tex`, `graphql`, `ini`, `nginx`, `vim`, `jsx`, `tsx`, `scss`, `sass`,
  `less`, `coffeescript`, `nim`, `zig`, `terraform`.
- Run B: 40 fenced blocks in the export for 40 in the file. An info string on the opening fence for 2: `dart` gave
  `dart`, `protobuf` gave `proto`. None for the other 38: `perl`, `r`, `lua`, `haskell`, `elixir`, `clojure`, `julia`,
  `matlab`, `ocaml`, `erlang`, `fsharp`, `groovy`, `objc`, `vb`, `scheme`, `lisp`, `fortran`, `cobol`, `pascal`,
  `delphi`, `asm`, `verilog`, `vhdl`, `latex`, `tex`, `graphql`, `ini`, `nginx`, `vim`, `jsx`, `tsx`, `scss`, `sass`,
  `less`, `coffeescript`, `nim`, `zig`, `terraform`.

**D4 forty languages** (input from live.py: a file of one fenced block for each of 40 info strings the record does not
hold; the two runs agree byte for byte):

- The import: the model's import gives the same Doc and another export.

  The export:

  ````text
  Para before the block.
  
  ```
  line 1 = 1
  ```
  
  ```
  line 2 = 2
  ```
  
  ```
  line 3 = 3
  ```
  
  ```
  line 4 = 4
  ```
  
  ```
  line 5 = 5
  ```
  
  ```
  line 6 = 6
  ```
  
  ```dart
  line 7 = 7
  ```
  
  ```
  line 8 = 8
  ```
  
  ```
  line 9 = 9
  ```
  
  ```
  line 10 = 10
  ```
  
  ```
  line 11 = 11
  ```
  
  ```
  line 12 = 12
  ```
  
  ```
  line 13 = 13
  ```
  
  ```
  line 14 = 14
  ```
  
  ```
  line 15 = 15
  ```
  
  ```
  line 16 = 16
  ```
  
  ```
  line 17 = 17
  ```
  
  ```
  line 18 = 18
  ```
  
  ```
  line 19 = 19
  ```
  
  ```
  line 20 = 20
  ```
  
  ```
  line 21 = 21
  ```
  
  ```
  line 22 = 22
  ```
  
  ```
  line 23 = 23
  ```
  
  ```
  line 24 = 24
  ```
  
  ```
  line 25 = 25
  ```
  
  ```
  line 26 = 26
  ```
  
  ```
  line 27 = 27
  ```
  
  ```proto
  line 28 = 28
  ```
  
  ```
  line 29 = 29
  ```
  
  ```
  line 30 = 30
  ```
  
  ```
  line 31 = 31
  ```
  
  ```
  line 32 = 32
  ```
  
  ```
  line 33 = 33
  ```
  
  ```
  line 34 = 34
  ```
  
  ```
  line 35 = 35
  ```
  
  ```
  line 36 = 36
  ```
  
  ```
  line 37 = 37
  ```
  
  ```
  line 38 = 38
  ```
  
  ```
  line 39 = 39
  ```
  
  ```
  line 40 = 40
  ```
  
  Para after the block.
  ````

  The Doc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 1 = 1\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 2 = 2\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 3 = 3\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 4 = 4\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 5 = 5\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 6 = 6\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line "{fontSize,foregroundColor,Roboto Mono}"7 
      "{fontSize,foregroundColor,Roboto Mono}"= "{fontSize,foregroundColor,Roboto Mono}"7\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 8 = 8\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 9 = 9\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 10 = 10\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 11 = 11\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 12 = 12\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 13 = 13\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 14 = 14\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 15 = 15\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 16 = 16\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 17 = 17\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 18 = 18\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 19 = 19\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 20 = 20\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 21 = 21\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 22 = 22\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 23 = 23\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 24 = 24\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 25 = 25\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 26 = 26\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 27 = 27\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line "{fontSize,foregroundColor,Roboto Mono}"28 
      "{fontSize,foregroundColor,Roboto Mono}"= "{fontSize,foregroundColor,Roboto Mono}"28\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 29 = 29\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 30 = 30\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 31 = 31\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 32 = 32\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 33 = 33\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 34 = 34\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 35 = 35\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 36 = 36\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 37 = 37\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 38 = 38\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 39 = 39\n"
  {foregroundColor}"\ue907""\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"line 40 = 40\n"
  {foregroundColor}"\ue907""\n"
  "Para after the block.\n"
  ```


## D2: characters no case shows Google keeping

Asked: A soft hyphen U+00AD; a flag of tag characters; U+2061 to U+2064; U+202A, U+202B, U+202D; a private-use
character; U+FFFC; U+0001, U+0008, U+001B. Each imported, and each sent by `insertText` on PA-001, all in one batch.
Read back: documents.get's text, the export.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [item-D2.json](item-D2.json).

Gathered from the file:

- D2 imported, run A, what documents.get holds between `a` and `b`: U+00AD soft hyphen: U+00AD; a flag of tag
  characters: U+1F3F4 U+E0067 U+E0062 U+E0065 U+E006E U+E0067 U+E007F; U+2061: U+2061; U+2062: U+2062; U+2063: U+2063;
  U+2064: U+2064; U+202A: U+202A; U+202B: U+202B; U+202D: U+202D; U+E000 private use: nothing; U+FFFC: U+FFFC; U+0001:
  nothing; U+0008: nothing; U+001B: nothing.
- D2 by insertText, run A, what documents.get holds between `a` and `b`: U+00AD soft hyphen: U+00AD; a flag of tag
  characters: U+1F3F4 U+E0067 U+E0062 U+E0065 U+E006E U+E0067 U+E007F; U+2061: U+2061; U+2062: U+2062; U+2063: U+2063;
  U+2064: U+2064; U+202A: U+202A; U+202B: U+202B; U+202D: U+202D; U+E000 private use: nothing; U+FFFC: U+FFFC; U+0001:
  nothing; U+0008: nothing; U+001B: nothing.

**D2 imported** (input from live.py: a paragraph for each character, `Q01 a?b` and on, between the two paragraphs every
case has; the two runs agree byte for byte):

- The import: the model's import gives another Doc and another export.

  The export:

  ```text
  Para before the block.
  
  Q01 a­b
  
  Q02 a🏴󠁧󠁢󠁥󠁮󠁧󠁿b
  
  Q03 a⁡b
  
  Q04 a⁢b
  
  Q05 a⁣b
  
  Q06 a⁤b
  
  Q07 a‪b
  
  Q08 a‫b
  
  Q09 a‭b
  
  Q10 ab
  
  Q11 a￼b
  
  Q12 ab
  
  Q13 ab
  
  Q14 ab
  
  Para after the block.
  ```

  The Doc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  "Q01 a\u00adb\n"
  "\n"
  "Q02 a\ud83c\udff4\udb40\udc67\udb40\udc62\udb40\udc65\udb40\udc6e\udb40\udc67\udb40\udc7fb\n"
  "\n"
  "Q03 a\u2061b\n"
  "\n"
  "Q04 a\u2062b\n"
  "\n"
  "Q05 a\u2063b\n"
  "\n"
  "Q06 a\u2064b\n"
  "\n"
  "Q07 a\u202ab\n"
  "\n"
  "Q08 a\u202bb\n"
  "\n"
  "Q09 a\u202db\n"
  "\n"
  "Q10 ab\n"
  "\n"
  "Q11 a\ufffcb\n"
  "\n"
  "Q12 ab\n"
  "\n"
  "Q13 ab\n"
  "\n"
  "Q14 ab\n"
  "\n"
  "Para after the block.\n"
  ```


**D2 by insertText** (input from cases.py, PA-001; the two runs agree byte for byte):

- **all in one batch**: `insertText` of 14 new paragraphs, `Q01 a?b` to `Q14 a?b`, each with one of the characters in
  place of `?`, at the end of `Para after the block.`, two newlines before each, as R6's new paragraph after a
  paragraph. Applied.
  The model gives another Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  + 
  + Q01 a­b
  + 
  + Q02 a🏴󠁧󠁢󠁥󠁮󠁧󠁿b
  + 
  + Q03 a⁡b
  + 
  + Q04 a⁢b
  + 
  + Q05 a⁣b
  + 
  + Q06 a⁤b
  + 
  + Q07 a‪b
  + 
  + Q08 a‫b
  + 
  + Q09 a‭b
  + 
  + Q10 ab
  + 
  + Q11 a￼b
  + 
  + Q12 ab
  + 
  + Q13 ab
  + 
  + Q14 ab
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + "Q01 a\u00adb\n"
  + "\n"
  + "Q02 a\ud83c\udff4\udb40\udc67\udb40\udc62\udb40\udc65\udb40\udc6e\udb40\udc67\udb40\udc7fb\n"
  + "\n"
  + "Q03 a\u2061b\n"
  + "\n"
  + "Q04 a\u2062b\n"
  + "\n"
  + "Q05 a\u2063b\n"
  + "\n"
  + "Q06 a\u2064b\n"
  + "\n"
  + "Q07 a\u202ab\n"
  + "\n"
  + "Q08 a\u202bb\n"
  + "\n"
  + "Q09 a\u202db\n"
  + "\n"
  + "Q10 ab\n"
  + "\n"
  + "Q11 a\ufffcb\n"
  + "\n"
  + "Q12 ab\n"
  + "\n"
  + "Q13 ab\n"
  + "\n"
  + "Q14 ab\n"
  ```

- **U+00AD soft hyphen alone**: only where the batch of all was refused: `insertText` of `\n\nQ01 aa?b` with U+00AD soft
  hyphen alone. Not sent: the batch before it was applied.
- **a flag of tag characters alone**: only where the batch of all was refused: `insertText` of `\n\nQ02 aa?b` with a
  flag of tag characters alone. Not sent: the batch before it was applied.
- **U+2061 alone**: only where the batch of all was refused: `insertText` of `\n\nQ03 aa?b` with U+2061 alone. Not sent:
  the batch before it was applied.
- **U+2062 alone**: only where the batch of all was refused: `insertText` of `\n\nQ04 aa?b` with U+2062 alone. Not sent:
  the batch before it was applied.
- **U+2063 alone**: only where the batch of all was refused: `insertText` of `\n\nQ05 aa?b` with U+2063 alone. Not sent:
  the batch before it was applied.
- **U+2064 alone**: only where the batch of all was refused: `insertText` of `\n\nQ06 aa?b` with U+2064 alone. Not sent:
  the batch before it was applied.
- **U+202A alone**: only where the batch of all was refused: `insertText` of `\n\nQ07 aa?b` with U+202A alone. Not sent:
  the batch before it was applied.
- **U+202B alone**: only where the batch of all was refused: `insertText` of `\n\nQ08 aa?b` with U+202B alone. Not sent:
  the batch before it was applied.
- **U+202D alone**: only where the batch of all was refused: `insertText` of `\n\nQ09 aa?b` with U+202D alone. Not sent:
  the batch before it was applied.
- **U+E000 private use alone**: only where the batch of all was refused: `insertText` of `\n\nQ10 aa?b` with U+E000
  private use alone. Not sent: the batch before it was applied.
- **U+FFFC alone**: only where the batch of all was refused: `insertText` of `\n\nQ11 aa?b` with U+FFFC alone. Not sent:
  the batch before it was applied.
- **U+0001 alone**: only where the batch of all was refused: `insertText` of `\n\nQ12 aa?b` with U+0001 alone. Not sent:
  the batch before it was applied.
- **U+0008 alone**: only where the batch of all was refused: `insertText` of `\n\nQ13 aa?b` with U+0008 alone. Not sent:
  the batch before it was applied.
- **U+001B alone**: only where the batch of all was refused: `insertText` of `\n\nQ14 aa?b` with U+001B alone. Not sent:
  the batch before it was applied.

## D5: new bullet lists

Asked: On PA-001, after `Para after the block.`: (a) one `*` item, `insertText` "\n\nWORDS" then
`createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE over it, with the empty paragraph before it; (b) two and three `*`
items, `insertText` "\n\nONE\nTWO[\nTHREE]" then `createParagraphBullets` over the items; (c) a `-` list, the same as
(b), then whether any preset or glyph gives `-` in the export. Read back: documents.get (listId, glyphSymbol of each
item) and the export.

Measured: 5 measurements, each on two Docs; the two runs agree in all 5. The file is [item-D5.json](item-D5.json).

**D5 (a) one item** (input from cases.py, PA-001; the two runs agree byte for byte):

- **the new list**: `insertText` of `\n\nDelta words` at the end of `Para after the block.`, then
  `createParagraphBullets` with `BULLET_DISC_CIRCLE_SQUARE` from the first item's start to the index after the last
  item's newline, which is the body's end, as md2gdoc's plan_b gives its range, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + * Delta words
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + bullet(●, {"underline": false}) "Delta words\n"
  ```

- **the range to the newline**: only where the batch before was refused: the same with the range ending at the last
  item's newline, as pilot 14 sent it. Not sent: the batch before it was applied.

**D5 (b) two items** (input from cases.py, PA-001; the two runs agree byte for byte):

- **the new list**: `insertText` of `\n\nDelta one\nDelta two` at the end of `Para after the block.`, then
  `createParagraphBullets` with `BULLET_DISC_CIRCLE_SQUARE` from the first item's start to the index after the last
  item's newline, which is the body's end, as md2gdoc's plan_b gives its range, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + * Delta one  
  + * Delta two
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + bullet(●, {"underline": false}) "Delta one\n"
  + bullet(●, {"underline": false}) "Delta two\n"
  ```

- **the range to the newline**: only where the batch before was refused: the same with the range ending at the last
  item's newline, as pilot 14 sent it. Not sent: the batch before it was applied.

**D5 (b) three items** (input from cases.py, PA-001; the two runs agree byte for byte):

- **the new list**: `insertText` of `\n\nDelta one\nDelta two\nDelta three` at the end of `Para after the block.`, then
  `createParagraphBullets` with `BULLET_DISC_CIRCLE_SQUARE` from the first item's start to the index after the last
  item's newline, which is the body's end, as md2gdoc's plan_b gives its range, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + * Delta one  
  + * Delta two  
  + * Delta three
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + bullet(●, {"underline": false}) "Delta one\n"
  + bullet(●, {"underline": false}) "Delta two\n"
  + bullet(●, {"underline": false}) "Delta three\n"
  ```

- **the range to the newline**: only where the batch before was refused: the same with the range ending at the last
  item's newline, as pilot 14 sent it. Not sent: the batch before it was applied.

**D5 (c) two items and the presets** (input from cases.py, PA-001; the two runs agree byte for byte):

- **the new list**: `insertText` of `\n\nDelta one\nDelta two` at the end of `Para after the block.`, then
  `createParagraphBullets` with `BULLET_DISC_CIRCLE_SQUARE` from the first item's start to the index after the last
  item's newline, which is the body's end, as md2gdoc's plan_b gives its range, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + * Delta one  
  + * Delta two
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + bullet(●, {"underline": false}) "Delta one\n"
  + bullet(●, {"underline": false}) "Delta two\n"
  ```

- **the range to the newline**: only where the batch before was refused: the same with the range ending at the last
  item's newline, as pilot 14 sent it. Not sent: the batch before it was applied.
- **BULLET_DIAMONDX_ARROW3D_SQUARE**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_DIAMONDX_ARROW3D_SQUARE`, over the items, from the first one's start to the last one's newline, one batch.
  Applied.
  The model gives the same Doc and the same export.
  The export is as before, byte for byte.

  The Doc's paragraphs:

  ```text
  - bullet(●, {"underline": false}) "Delta one\n"
  - bullet(●, {"underline": false}) "Delta two\n"
  + bullet(❖, {"underline": false}) "Delta one\n"
  + bullet(❖, {"underline": false}) "Delta two\n"
  ```

- **BULLET_ARROW_DIAMOND_DISC**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_ARROW_DIAMOND_DISC`, over the items, from the first one's start to the last one's newline, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - * Delta one  
  - * Delta two
  + - Delta one  
  + - Delta two
  ```

  The Doc's paragraphs:

  ```text
  - bullet(❖, {"underline": false}) "Delta one\n"
  - bullet(❖, {"underline": false}) "Delta two\n"
  + bullet(➔, {"underline": false}) "Delta one\n"
  + bullet(➔, {"underline": false}) "Delta two\n"
  ```

- **BULLET_STAR_CIRCLE_SQUARE**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_STAR_CIRCLE_SQUARE`, over the items, from the first one's start to the last one's newline, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Delta one  
  - - Delta two
  + * Delta one  
  + * Delta two
  ```

  The Doc's paragraphs:

  ```text
  - bullet(➔, {"underline": false}) "Delta one\n"
  - bullet(➔, {"underline": false}) "Delta two\n"
  + bullet(★, {"underline": false}) "Delta one\n"
  + bullet(★, {"underline": false}) "Delta two\n"
  ```

- **BULLET_ARROW3D_CIRCLE_SQUARE**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_ARROW3D_CIRCLE_SQUARE`, over the items, from the first one's start to the last one's newline, one batch.
  Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - * Delta one  
  - * Delta two
  + - Delta one  
  + - Delta two
  ```

  The Doc's paragraphs:

  ```text
  - bullet(★, {"underline": false}) "Delta one\n"
  - bullet(★, {"underline": false}) "Delta two\n"
  + bullet(➢, {"underline": false}) "Delta one\n"
  + bullet(➢, {"underline": false}) "Delta two\n"
  ```

- **BULLET_LEFTTRIANGLE_DIAMOND_DISC**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_LEFTTRIANGLE_DIAMOND_DISC`, over the items, from the first one's start to the last one's newline, one batch.
  Applied.
  The model gives the same Doc and the same export.
  The export is as before, byte for byte.

  The Doc's paragraphs:

  ```text
  - bullet(➢, {"underline": false}) "Delta one\n"
  - bullet(➢, {"underline": false}) "Delta two\n"
  + bullet(◄, {"underline": false}) "Delta one\n"
  + bullet(◄, {"underline": false}) "Delta two\n"
  ```

- **BULLET_DIAMONDX_HOLLOWDIAMOND_SQUARE**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_DIAMONDX_HOLLOWDIAMOND_SQUARE`, over the items, from the first one's start to the last one's newline, one
  batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Delta one  
  - - Delta two
  + * Delta one  
  + * Delta two
  ```

  The Doc's paragraphs:

  ```text
  - bullet(◄, {"underline": false}) "Delta one\n"
  - bullet(◄, {"underline": false}) "Delta two\n"
  + bullet(❖, {"underline": false}) "Delta one\n"
  + bullet(❖, {"underline": false}) "Delta two\n"
  ```

- **BULLET_DIAMOND_CIRCLE_SQUARE**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_DIAMOND_CIRCLE_SQUARE`, over the items, from the first one's start to the last one's newline, one batch.
  Applied.
  The model gives the same Doc and the same export.
  The export is as before, byte for byte.

  The Doc's paragraphs:

  ```text
  - bullet(❖, {"underline": false}) "Delta one\n"
  - bullet(❖, {"underline": false}) "Delta two\n"
  + bullet(◆, {"underline": false}) "Delta one\n"
  + bullet(◆, {"underline": false}) "Delta two\n"
  ```


**D5 (c) three items and the presets** (input from cases.py, PA-001; the two runs agree byte for byte):

- **the new list**: `insertText` of `\n\nDelta one\nDelta two\nDelta three` at the end of `Para after the block.`, then
  `createParagraphBullets` with `BULLET_DISC_CIRCLE_SQUARE` from the first item's start to the index after the last
  item's newline, which is the body's end, as md2gdoc's plan_b gives its range, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + * Delta one  
  + * Delta two  
  + * Delta three
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + bullet(●, {"underline": false}) "Delta one\n"
  + bullet(●, {"underline": false}) "Delta two\n"
  + bullet(●, {"underline": false}) "Delta three\n"
  ```

- **the range to the newline**: only where the batch before was refused: the same with the range ending at the last
  item's newline, as pilot 14 sent it. Not sent: the batch before it was applied.
- **BULLET_DIAMONDX_ARROW3D_SQUARE**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_DIAMONDX_ARROW3D_SQUARE`, over the items, from the first one's start to the last one's newline, one batch.
  Applied.
  The model gives the same Doc and the same export.
  The export is as before, byte for byte.

  The Doc's paragraphs:

  ```text
  - bullet(●, {"underline": false}) "Delta one\n"
  - bullet(●, {"underline": false}) "Delta two\n"
  - bullet(●, {"underline": false}) "Delta three\n"
  + bullet(❖, {"underline": false}) "Delta one\n"
  + bullet(❖, {"underline": false}) "Delta two\n"
  + bullet(❖, {"underline": false}) "Delta three\n"
  ```

- **BULLET_ARROW_DIAMOND_DISC**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_ARROW_DIAMOND_DISC`, over the items, from the first one's start to the last one's newline, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - * Delta one  
  - * Delta two  
  - * Delta three
  + - Delta one  
  + - Delta two  
  + - Delta three
  ```

  The Doc's paragraphs:

  ```text
  - bullet(❖, {"underline": false}) "Delta one\n"
  - bullet(❖, {"underline": false}) "Delta two\n"
  - bullet(❖, {"underline": false}) "Delta three\n"
  + bullet(➔, {"underline": false}) "Delta one\n"
  + bullet(➔, {"underline": false}) "Delta two\n"
  + bullet(➔, {"underline": false}) "Delta three\n"
  ```

- **BULLET_STAR_CIRCLE_SQUARE**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_STAR_CIRCLE_SQUARE`, over the items, from the first one's start to the last one's newline, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Delta one  
  - - Delta two  
  - - Delta three
  + * Delta one  
  + * Delta two  
  + * Delta three
  ```

  The Doc's paragraphs:

  ```text
  - bullet(➔, {"underline": false}) "Delta one\n"
  - bullet(➔, {"underline": false}) "Delta two\n"
  - bullet(➔, {"underline": false}) "Delta three\n"
  + bullet(★, {"underline": false}) "Delta one\n"
  + bullet(★, {"underline": false}) "Delta two\n"
  + bullet(★, {"underline": false}) "Delta three\n"
  ```

- **BULLET_ARROW3D_CIRCLE_SQUARE**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_ARROW3D_CIRCLE_SQUARE`, over the items, from the first one's start to the last one's newline, one batch.
  Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - * Delta one  
  - * Delta two  
  - * Delta three
  + - Delta one  
  + - Delta two  
  + - Delta three
  ```

  The Doc's paragraphs:

  ```text
  - bullet(★, {"underline": false}) "Delta one\n"
  - bullet(★, {"underline": false}) "Delta two\n"
  - bullet(★, {"underline": false}) "Delta three\n"
  + bullet(➢, {"underline": false}) "Delta one\n"
  + bullet(➢, {"underline": false}) "Delta two\n"
  + bullet(➢, {"underline": false}) "Delta three\n"
  ```

- **BULLET_LEFTTRIANGLE_DIAMOND_DISC**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_LEFTTRIANGLE_DIAMOND_DISC`, over the items, from the first one's start to the last one's newline, one batch.
  Applied.
  The model gives the same Doc and the same export.
  The export is as before, byte for byte.

  The Doc's paragraphs:

  ```text
  - bullet(➢, {"underline": false}) "Delta one\n"
  - bullet(➢, {"underline": false}) "Delta two\n"
  - bullet(➢, {"underline": false}) "Delta three\n"
  + bullet(◄, {"underline": false}) "Delta one\n"
  + bullet(◄, {"underline": false}) "Delta two\n"
  + bullet(◄, {"underline": false}) "Delta three\n"
  ```

- **BULLET_DIAMONDX_HOLLOWDIAMOND_SQUARE**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_DIAMONDX_HOLLOWDIAMOND_SQUARE`, over the items, from the first one's start to the last one's newline, one
  batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Delta one  
  - - Delta two  
  - - Delta three
  + * Delta one  
  + * Delta two  
  + * Delta three
  ```

  The Doc's paragraphs:

  ```text
  - bullet(◄, {"underline": false}) "Delta one\n"
  - bullet(◄, {"underline": false}) "Delta two\n"
  - bullet(◄, {"underline": false}) "Delta three\n"
  + bullet(❖, {"underline": false}) "Delta one\n"
  + bullet(❖, {"underline": false}) "Delta two\n"
  + bullet(❖, {"underline": false}) "Delta three\n"
  ```

- **BULLET_DIAMOND_CIRCLE_SQUARE**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_DIAMOND_CIRCLE_SQUARE`, over the items, from the first one's start to the last one's newline, one batch.
  Applied.
  The model gives the same Doc and the same export.
  The export is as before, byte for byte.

  The Doc's paragraphs:

  ```text
  - bullet(❖, {"underline": false}) "Delta one\n"
  - bullet(❖, {"underline": false}) "Delta two\n"
  - bullet(❖, {"underline": false}) "Delta three\n"
  + bullet(◆, {"underline": false}) "Delta one\n"
  + bullet(◆, {"underline": false}) "Delta two\n"
  + bullet(◆, {"underline": false}) "Delta three\n"
  ```


## D7: a loose list's empty line when items around it are deleted

Asked: (a) `## H\n\nP.\n\n* a\n* b\n\n* c\n\n## E` imported; `P.`, `a` and `b` deleted by their ranges as the writer
does (deleteContentRange of each paragraph with its break). (b) `1. a\n\n1. b\n2. c`, `b` deleted. Read back:
documents.get (the empty paragraph's indent, the list ids) and the export.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [item-D7.json](item-D7.json).

**D7 (a) P., a and b deleted** (input from live.py: the file b2-live's D7 (a) names; the two runs agree byte for byte):

- **delete**: `deleteContentRange` of the paragraphs `P.`, `a` and `b`, each with its break, one batch, the last first.
  Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - P.
  - 
  - * a  
  -     
  - * b  
  -     
  ```

  The Doc's paragraphs:

  ```text
  - "P.\n"
  - bullet(●) "a\n"
  - bullet(●) "b\n"
  ```


**D7 (b) b deleted** (input from live.py: the file b2-live's D7 (b) names; the two runs agree byte for byte):

- **delete**: `deleteContentRange` of the paragraph `b` with its break. Applied.
  The model gives the same Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  - 2. b  
  - 3. c
  + 2. c
  ```

  The Doc's paragraphs:

  ```text
  - bullet(DECIMAL) "b\n"
  ```


## D8: a blank line between a bullet item and a box item

Asked: Part (a) alone: `* a\n\n* [ ] b`, `* a\n* [ ] b`, `+ a\n\n+ [ ] b`, `1. a\n\n2. [ ] b` and `* [ ] a\n\n* b`, each
between two paragraphs, imported: does the export keep the blank line, and which characters does it write?

Measured: 5 measurements, each on two Docs; the two runs agree in all 5. The file is [item-D8.json](item-D8.json).

**D8 (a) 1** (input from live.py: the file b2-live's D8 names, between the two paragraphs every case has; the two runs
agree byte for byte):

- The import: the model's import gives the same Doc and the same export.

  The export:

  ```text
  Para before the block.
  
  * a  
      
  - [ ] b
  
  Para after the block.
  ```

  The Doc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  bullet(●) "a\n"
  "\n"
  bullet(GLYPH_TYPE_UNSPECIFIED) "b\n"
  "\n"
  "Para after the block.\n"
  ```


**D8 (a) 2** (input from live.py: the file b2-live's D8 names, between the two paragraphs every case has; the two runs
agree byte for byte):

- The import: the model's import gives the same Doc and the same export.

  The export:

  ```text
  Para before the block.
  
  * a  
  - [ ] b
  
  Para after the block.
  ```

  The Doc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  bullet(●) "a\n"
  bullet(GLYPH_TYPE_UNSPECIFIED) "b\n"
  "\n"
  "Para after the block.\n"
  ```


**D8 (a) 3** (input from live.py: the file b2-live's D8 names, between the two paragraphs every case has; the two runs
agree byte for byte):

- The import: the model's import gives the same Doc and the same export.

  The export:

  ```text
  Para before the block.
  
  + a  
      
  - [ ] b
  
  Para after the block.
  ```

  The Doc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  bullet(+) "a\n"
  "\n"
  bullet(GLYPH_TYPE_UNSPECIFIED) "b\n"
  "\n"
  "Para after the block.\n"
  ```


**D8 (a) 4** (input from live.py: the file b2-live's D8 names, between the two paragraphs every case has; the two runs
agree byte for byte):

- The import: the model's import gives the same Doc and another export.

  The export:

  ```text
  Para before the block.
  
  1. a  
       
  - [ ] b
  
  Para after the block.
  ```

  The Doc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  bullet(DECIMAL) "a\n"
  "\n"
  bullet(GLYPH_TYPE_UNSPECIFIED) "b\n"
  "\n"
  "Para after the block.\n"
  ```


**D8 (a) 5** (input from live.py: the file b2-live's D8 names, between the two paragraphs every case has; the two runs
agree byte for byte):

- The import: the model's import gives the same Doc and the same export.

  The export:

  ```text
  Para before the block.
  
  - [ ] a  
      
  * b
  
  Para after the block.
  ```

  The Doc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  bullet(GLYPH_TYPE_UNSPECIFIED) "a\n"
  "\n"
  bullet(●) "b\n"
  "\n"
  "Para after the block.\n"
  ```


## C1: a code block written line by line

Asked: CB-001: the first line deleted; the second line's words all changed; the last line deleted. CB-013: the second
edit. Each by the requests the writer sends with the shape's guard lifted.

Measured: 4 measurements, each on two Docs; the two runs agree in all 4. The file is [item-C1.json](item-C1.json).

**C1 CB-001 first line deleted** (input from cases.py, CB-001; the two runs agree byte for byte):

- **write**: the file's code block with its first line deleted (`alpha = 1` deleted): the requests md2gdoc's plan_b
  plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - alpha = 1
  ```

  The Doc's paragraphs:

  ```text
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  + {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"beta = 2"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"gamma = 3"{fontSize,foregroundColor,Roboto Mono}"\n"
  ```


**C1 CB-001 second line's words all changed** (input from cases.py, CB-001; the two runs agree byte for byte):

- **write**: the file's code block with its second line's words all changed (`beta = 2` made `delta = 4`): the requests
  md2gdoc's plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - beta = 2
  + delta = 4
  ```

  The Doc's paragraphs:

  ```text
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  + {fontSize,foregroundColor,Roboto Mono}"delta = 4"{fontSize,foregroundColor,Roboto Mono}"\n"
  ```


**C1 CB-001 last line deleted** (input from cases.py, CB-001; the two runs agree byte for byte):

- **write**: the file's code block with its last line deleted (`gamma = 3` deleted): the requests md2gdoc's plan_b plans
  for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - gamma = 3
  ```

  The Doc's paragraphs:

  ```text
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  ```


**C1 CB-013 second line's words all changed** (input from cases.py, CB-013; the two runs agree byte for byte):

- **write**: the file's code block with its second line's words all changed (`alpha = 1` made `delta = 4`): the requests
  md2gdoc's plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - alpha = 1
  + delta = 4
  ```

  The Doc's paragraphs:

  ```text
  - {fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  + {fontSize,foregroundColor,Roboto Mono}"delta = 4"{fontSize,foregroundColor,Roboto Mono}"\n"
  ```


## C2: a style on a paragraph's last word

Asked: CS-001, EM-001: the last word made `code`, then *em*: `updateTextStyle` with the range ending at the paragraph's
newline.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [item-C2.json](item-C2.json).

**C2 CS-001** (input from cases.py, CS-001; the two runs agree byte for byte):

- **code**: `updateTextStyle` with md2gdoc's code style (`weightedFontFamily` Roboto Mono) over the paragraph's last
  word `it.`, the range ending at the paragraph's newline. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with `alpha code` in it.
  + A line with `alpha code` in `it.`
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{foregroundColor,Roboto Mono}"alpha code"" in it.\n"
  + "A line with "{foregroundColor,Roboto Mono}"alpha code"" in "{Roboto Mono}"it.\n"
  ```

- **em**: `updateTextStyle` with `italic` over the last word `block.` of `Para before the block.`, the range ending at
  its newline: an em on a paragraph's last word, put on another paragraph than the code, since one style on top of the
  other is no shape of the writer (`unproven`). Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the *block.*
  ```

  The Doc's paragraphs:

  ```text
  - "Para before the block.\n"
  + "Para before the "{italic}"block.\n"
  ```


**C2 EM-001** (input from cases.py, EM-001; the two runs agree byte for byte):

- **code**: `updateTextStyle` with md2gdoc's code style (`weightedFontFamily` Roboto Mono) over the paragraph's last
  word `words.`, the range ending at the paragraph's newline. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with **alpha bold** and *beta italic* words.
  + A line with **alpha bold** and *beta italic* `words.`
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{bold}"alpha bold"" and "{italic}"beta italic"" words.\n"
  + "A line with "{bold}"alpha bold"" and "{italic}"beta italic"" "{Roboto Mono}"words.\n"
  ```

- **em**: `updateTextStyle` with `italic` over the last word `block.` of `Para before the block.`, the range ending at
  its newline: an em on a paragraph's last word, put on another paragraph than the code, since one style on top of the
  other is no shape of the writer (`unproven`). Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the *block.*
  ```

  The Doc's paragraphs:

  ```text
  - "Para before the block.\n"
  + "Para before the "{italic}"block.\n"
  ```


## C3: words changed at the end of an item, a box, a heading, a quote and a cell

Asked: LI-001, TL-001, HD-005, BQ-001, TB-001: the last word of the unit changed; for TB-001 and HD-005 also a middle
word (deleteContentRange and insertText at those places).

Measured: 5 measurements, each on two Docs; the two runs agree in all 5. The file is [item-C3.json](item-C3.json).

**C3 LI-001** (input from cases.py, LI-001; the two runs agree byte for byte):

- **`Gamma item three` made `Gamma item zeta`**: an item's last word: the requests md2gdoc's plan_b plans for the file's
  change on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Gamma item three
  + - Gamma item zeta
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Gamma item three\n"
  + bullet(-) "Gamma item zeta\n"
  ```


**C3 TL-001** (input from cases.py, TL-001; the two runs agree byte for byte):

- **`Beta task two` made `Beta task zeta`**: the ticked box's last word: the requests md2gdoc's plan_b plans for the
  file's change on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Beta task two  
  + - [x] Beta task zeta  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task zeta\n"
  ```


**C3 HD-005** (input from cases.py, HD-005; the two runs agree byte for byte):

- **`Alpha heading here` made `Alpha heading zeta`**: the heading's last word, then a middle word, inside its bold: the
  requests md2gdoc's plan_b plans for the file's change on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - ## **Alpha heading here**
  + ## **Alpha heading zeta**
  ```

  The Doc's paragraphs:

  ```text
  - HEADING_2 {bold}"Alpha heading here""\n"
  + HEADING_2 {bold}"Alpha heading ""zeta""\n"
  ```

- **`Alpha heading zeta` made `Alpha delta zeta`**: the heading's last word, then a middle word, inside its bold: the
  requests md2gdoc's plan_b plans for the file's change on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - ## **Alpha heading zeta**
  + ## **Alpha delta zeta**
  ```

  The Doc's paragraphs:

  ```text
  - HEADING_2 {bold}"Alpha heading ""zeta""\n"
  + HEADING_2 {bold}"Alpha ""delta"{bold}" ""zeta""\n"
  ```


**C3 BQ-001** (input from cases.py, BQ-001; the two runs agree byte for byte):

- **`beta quote two` made `beta quote zeta`**: the quote's last word: the requests md2gdoc's plan_b plans for the file's
  change on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - > Alpha quote one beta quote two
  + > Alpha quote one beta quote zeta
  ```

  The Doc's paragraphs:

  ```text
  - "Alpha quote one beta quote two\n"
  + "Alpha quote one beta quote zeta\n"
  ```


**C3 TB-001** (input from cases.py, TB-001; the two runs agree byte for byte):

- **`three` made `zeta`**: the last cell's word, then the first word inside a cell: the requests md2gdoc's plan_b plans
  for the file's change on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | gamma cell | three |
  + | gamma cell | zeta |
  ```

  The Doc's paragraphs:

  ```text
  - cell 2,1: "three\n"
  + cell 2,1: "zeta\n"
  ```

- **`alpha cell` made `delta cell`**: the last cell's word, then the first word inside a cell: the requests md2gdoc's
  plan_b plans for the file's change on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | alpha cell | one |
  + | delta cell | one |
  ```

  The Doc's paragraphs:

  ```text
  - cell 1,0: "alpha cell\n"
  + cell 1,0: "delta cell\n"
  ```


## C5: the untick of a real tick by R6's pair

Asked: deleteParagraphBullets then createParagraphBullets BULLET_CHECKBOX, on TL-001 with the first, the middle and the
last item ticked, and on a list of one ticked item. Read back: each item's listId and the export.

Measured: 4 measurements, each on two Docs; the two runs agree in all 4. The file is [item-C5.json](item-C5.json).

Gathered from the file:

- C5 the first item ticked, run A, each item's list before: `Alpha task one` LIST_1, `Beta task two` LIST_1,
  `Gamma task three` LIST_1; after the untick: `Alpha task one` LIST_2, `Beta task two` LIST_1, `Gamma task three`
  LIST_1.
- C5 the middle item ticked, run A, each item's list before: `Alpha task one` LIST_1, `Beta task two` LIST_1,
  `Gamma task three` LIST_1; after the untick: `Alpha task one` LIST_1, `Beta task two` LIST_2, `Gamma task three`
  LIST_1.
- C5 the last item ticked, run A, each item's list before: `Alpha task one` LIST_1, `Beta task two` LIST_1,
  `Gamma task three` LIST_1; after the untick: `Alpha task one` LIST_1, `Beta task two` LIST_1, `Gamma task three`
  LIST_2.
- C5 a list of one ticked item, run A, each item's list before: `Alpha task one` LIST_1; after the untick:
  `Alpha task one` LIST_2.

**C5 the first item ticked** (input from live.py: TL-001 with another item ticked, or a list of its one item; the two
runs agree byte for byte):

- **untick**: R6's pair over the ticked item `Alpha task one`'s text, its newline left out: `deleteParagraphBullets`,
  then `createParagraphBullets` with `BULLET_CHECKBOX`, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Alpha task one  
  + - [ ] Alpha task one  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Alpha task one\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Alpha task one\n"
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.

**C5 the middle item ticked** (input from cases.py, TL-001; the two runs agree byte for byte):

- **untick**: R6's pair over the ticked item `Beta task two`'s text, its newline left out: `deleteParagraphBullets`,
  then `createParagraphBullets` with `BULLET_CHECKBOX`, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Beta task two  
  + - [ ] Beta task two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.

**C5 the last item ticked** (input from live.py: TL-001 with another item ticked, or a list of its one item; the two
runs agree byte for byte):

- **untick**: R6's pair over the ticked item `Gamma task three`'s text, its newline left out: `deleteParagraphBullets`,
  then `createParagraphBullets` with `BULLET_CHECKBOX`, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Gamma task three
  + - [ ] Gamma task three
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Gamma task three\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Gamma task three\n"
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.

**C5 a list of one ticked item** (input from live.py: TL-001 with another item ticked, or a list of its one item; the
two runs agree byte for byte):

- **untick**: R6's pair over the ticked item `Alpha task one`'s text, its newline left out: `deleteParagraphBullets`,
  then `createParagraphBullets` with `BULLET_CHECKBOX`, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Alpha task one
  + - [ ] Alpha task one
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Alpha task one\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Alpha task one\n"
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.

## C6: a link beside a link, and a link's address changed

Asked: LK-001: a link put on words one space from another link, and a link's address changed in place. Read back:
documents.get's link per run.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [item-C6.json](item-C6.json).

Gathered from the file:

- C6 a link one space from a link, run A, the links before: `alpha link` to `https://example.com/page-one`; after:
  `alpha link` to `https://example.com/page-one`, `in` to `https://example.com/page-two`.
- C6 a link's address changed in place, run A, the links before: `alpha link` to `https://example.com/page-one`; after:
  `alpha link` to `https://example.com/page-two`.

**C6 a link one space from a link** (input from cases.py, LK-001; the two runs agree byte for byte):

- **link**: `updateTextStyle` with the link `https://example.com/page-two` over `in`, one space after the link
  `alpha link`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with [alpha link](https://example.com/page-one) in it.
  + A line with [alpha link](https://example.com/page-one) [in](https://example.com/page-two) it.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{foregroundColor,link,underline}"alpha link"" in it.\n"
  + "A line with "{foregroundColor,link,underline}"alpha link"" "{foregroundColor,link,underline}"in"" it.\n"
  ```


**C6 a link's address changed in place** (input from cases.py, LK-001; the two runs agree byte for byte):

- **address**: `updateTextStyle` with the link `https://example.com/page-two` over the whole of the link's words
  `alpha link`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with [alpha link](https://example.com/page-one) in it.
  + A line with [alpha link](https://example.com/page-two) in it.
  ```


## M7: the config file

Asked: The config file: written by the first real command, read back, read lacking a key, a value changed (tick:
replace) and a tick synced.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [item-M7.json](item-M7.json).

**M7 (a) written, read back, a key lacking** (input from cases.py, PA-001; the two runs agree byte for byte):

- What PD-005 says the run does: `config.yaml` written with every option and its default; the key lacking appended, no
  other line touched; the edit by requests.
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: a word put in the file, `Para before the block.` made `Para before the first block.`, then `md2gdoc sync`,
  the first real command in a config directory that holds no `config.yaml`. Exit 0; the way: requests; 1 request in 1
  batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 1 requests
  ```

  The edit made in the file:

  ```text
  - Para before the block.
  + Para before the first block.
  ```

  The export:

  ```text
  - Para before the block.
  + Para before the first block.
  ```

- **a key lacking**: the `read_gap` line taken out of the `config.yaml` the sync wrote. The config file is then as
  below.

  ```text
  # md2gdoc's settings for every synced file (PD-005). A file's own setting is a key of its FILE.gdoc.json;
  # a flag of a run comes first, then the environment, then the state file, then this file.
  
  # the profile a run logs in with (--account, $MD2GDOC_ACCOUNT)
  account: default
  # the Drive scope a new profile asks for (--scope)
  scope: drive.file
  # scope: drive
  # the footer at the Doc's end (--no-footer at init)
  footer: true
  # footer: false
  # refuse a whole replace (--edits-only at init)
  edits_only: false
  # edits_only: true
  # a box ticked in the file: `[x] ` before the text, or a whole replace
  tick: literal
  # tick: replace
  # seconds between the two exports of a read, 2 to 60
  ```

- **read back**: `md2gdoc sync` with nothing changed: the config file read with a key lacking, which the command
  appends. Exit 0; the way: nothing written; the closing check: not run: no requests sent; the Doc reads as the file
  after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The config file after:

  ```text
  # md2gdoc's settings for every synced file (PD-005). A file's own setting is a key of its FILE.gdoc.json;
  # a flag of a run comes first, then the environment, then the state file, then this file.
  
  # the profile a run logs in with (--account, $MD2GDOC_ACCOUNT)
  account: default
  # the Drive scope a new profile asks for (--scope)
  scope: drive.file
  # scope: drive
  # the footer at the Doc's end (--no-footer at init)
  footer: true
  # footer: false
  # refuse a whole replace (--edits-only at init)
  edits_only: false
  # edits_only: true
  # a box ticked in the file: `[x] ` before the text, or a whole replace
  tick: literal
  # tick: replace
  # seconds between the two exports of a read, 2 to 60
  # seconds between the two exports of a read, 2 to 60
  read_gap: 2
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

  The config file after:

  ```text
  # md2gdoc's settings for every synced file (PD-005). A file's own setting is a key of its FILE.gdoc.json;
  # a flag of a run comes first, then the environment, then the state file, then this file.
  
  # the profile a run logs in with (--account, $MD2GDOC_ACCOUNT)
  account: default
  # the Drive scope a new profile asks for (--scope)
  scope: drive.file
  # scope: drive
  # the footer at the Doc's end (--no-footer at init)
  footer: true
  # footer: false
  # refuse a whole replace (--edits-only at init)
  edits_only: false
  # edits_only: true
  # a box ticked in the file: `[x] ` before the text, or a whole replace
  tick: literal
  # tick: replace
  # seconds between the two exports of a read, 2 to 60
  # seconds between the two exports of a read, 2 to 60
  read_gap: 2
  ```


**M7 (b) tick: replace, and a tick synced** (input from cases.py, TL-001; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, WHOLE["tick"].
- **tick: replace**: `config.yaml` written as md2gdoc writes it, `tick: literal` made `tick: replace`. The config file
  is then as below.

  ```text
  # md2gdoc's settings for every synced file (PD-005). A file's own setting is a key of its FILE.gdoc.json;
  # a flag of a run comes first, then the environment, then the state file, then this file.
  
  # the profile a run logs in with (--account, $MD2GDOC_ACCOUNT)
  account: default
  # the Drive scope a new profile asks for (--scope)
  scope: drive.file
  # scope: drive
  # the footer at the Doc's end (--no-footer at init)
  footer: true
  # footer: false
  # refuse a whole replace (--edits-only at init)
  edits_only: false
  # edits_only: true
  # a box ticked in the file: `[x] ` before the text, or a whole replace
  tick: replace
  # tick: replace
  # seconds between the two exports of a read, 2 to 60
  read_gap: 2
  ```

- **tick**: `- [ ] Alpha task one` ticked in the file, `- [x]`, then `md2gdoc sync`. Exit 0; the way: whole replace
  (`tick: replace` writes a box's state by the whole replace); the closing check: not run: no requests sent; the Doc
  reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: `tick: replace` writes a box's state by the whole replace
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (`tick: replace` writes a box's state by the whole replace)
  ```

  The edit made in the file:

  ```text
  - - [ ] Alpha task one
  + - [x] Alpha task one
  ```

  The config file after:

  ```text
  # md2gdoc's settings for every synced file (PD-005). A file's own setting is a key of its FILE.gdoc.json;
  # a flag of a run comes first, then the environment, then the state file, then this file.
  
  # the profile a run logs in with (--account, $MD2GDOC_ACCOUNT)
  account: default
  # the Drive scope a new profile asks for (--scope)
  scope: drive.file
  # scope: drive
  # the footer at the Doc's end (--no-footer at init)
  footer: true
  # footer: false
  # refuse a whole replace (--edits-only at init)
  edits_only: false
  # edits_only: true
  # a box ticked in the file: `[x] ` before the text, or a whole replace
  tick: replace
  # tick: replace
  # seconds between the two exports of a read, 2 to 60
  read_gap: 2
  ```

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [x] Alpha task one  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The config file after:

  ```text
  # md2gdoc's settings for every synced file (PD-005). A file's own setting is a key of its FILE.gdoc.json;
  # a flag of a run comes first, then the environment, then the state file, then this file.
  
  # the profile a run logs in with (--account, $MD2GDOC_ACCOUNT)
  account: default
  # the Drive scope a new profile asks for (--scope)
  scope: drive.file
  # scope: drive
  # the footer at the Doc's end (--no-footer at init)
  footer: true
  # footer: false
  # refuse a whole replace (--edits-only at init)
  edits_only: false
  # edits_only: true
  # a box ticked in the file: `[x] ` before the text, or a whole replace
  tick: replace
  # tick: replace
  # seconds between the two exports of a read, 2 to 60
  read_gap: 2
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

  The config file after:

  ```text
  # md2gdoc's settings for every synced file (PD-005). A file's own setting is a key of its FILE.gdoc.json;
  # a flag of a run comes first, then the environment, then the state file, then this file.
  
  # the profile a run logs in with (--account, $MD2GDOC_ACCOUNT)
  account: default
  # the Drive scope a new profile asks for (--scope)
  scope: drive.file
  # scope: drive
  # the footer at the Doc's end (--no-footer at init)
  footer: true
  # footer: false
  # refuse a whole replace (--edits-only at init)
  edits_only: false
  # edits_only: true
  # a box ticked in the file: `[x] ` before the text, or a whole replace
  tick: replace
  # tick: replace
  # seconds between the two exports of a read, 2 to 60
  read_gap: 2
  ```


## M8: the footer by the writer's requests on a live id

Asked: R8's first clause on a live Doc id (the record masks ids): the footer written by the writer's requests, its link
the Doc's own, on an id with `_` beside `-`.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [item-M8.json](item-M8.json).

**M8 (b) the paragraph before the footer changed** (input from cases.py, PA-001; the two runs agree byte for byte):

- What PD-005 says the run does: requests, the footer's time line among them, its link the Doc's own (R8).
- **init**: md2gdoc's own `init`, exit 0.
- **write**: `Para after the block.`, the last paragraph before the footer, made `Para after the last block.` in the
  file, then `md2gdoc sync`. Exit 0; the way: whole replace (hole W11 of PD-005: a style or a link taken off words); the
  closing check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W11 of PD-005: a style or a link taken off words
  the Doc reads otherwise than the file after Google's import; `pull --force` would write it back (docs/features.md 
      lists what the converter loses):
  --- case.md (sent)
  +++ case.md (Doc)
  @@ -1,12 +1,11 @@
   Para before the block.
  -Alpha line one
  -beta line two
  +Alpha line one beta line two
   Para after the last block.
   Read-only Footer For Sync
  -* md2gdoc sync last change: 0000-00-00 00:01am ZZZ
  -* `case.md`
  -* https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk
  +* md2gdoc sync last change: 0000-00-00 00:01am ZZZ  
  +* `case.md`  
  +* [https\://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk](https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W11 of PD-005: a style or a link taken off words)
  ```

  The edit made in the file:

  ```text
  - Para after the block.
  + Para after the last block.
  ```

  What md2gdoc wrote to the file:

  ```text
  - * md2gdoc sync last change: 0000-00-00 00:00am ZZZ
  + * md2gdoc sync last change: 0000-00-00 00:01am ZZZ
  ```

  The export:

  ```text
  - Alpha line one  
  - beta line two
  + Alpha line one beta line two
  - Para after the block.
  + Para after the last block.
  - * md2gdoc sync last change: 0000-00-00 00:00am ZZZ  
  + * md2gdoc sync last change: 0000-00-00 00:01am ZZZ  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para before the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para before the block.
  + Para before the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para before the block.
  + Para before the Edited.
  - * md2gdoc sync last change: 0000-00-00 00:01am ZZZ
  + * md2gdoc sync last change: 0000-00-00 00:04am ZZZ
  ```


**M8 (a) a word changed, the footer's time with it** (input from cases.py, PA-001; the two runs agree byte for byte):

- What PD-005 says the run does: requests, the footer's time line among them, its link the Doc's own (R8).
- **init**: md2gdoc's own `init`, exit 0.
- **write**: `Alpha line one` made `Alpha line uno` in the file, then `md2gdoc sync`: the footer's time is written with
  it. Exit 0; the way: whole replace (hole W11 of PD-005: a style or a link taken off words); the closing check: not
  run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W11 of PD-005: a style or a link taken off words
  the Doc reads otherwise than the file after Google's import; `pull --force` would write it back (docs/features.md 
      lists what the converter loses):
  --- case.md (sent)
  +++ case.md (Doc)
  @@ -1,12 +1,11 @@
   Para before the block.
  -Alpha line uno
  -beta line two
  +Alpha line uno beta line two
   Para after the block.
   Read-only Footer For Sync
  -* md2gdoc sync last change: 0000-00-00 00:01am ZZZ
  -* `case.md`
  -* https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk
  +* md2gdoc sync last change: 0000-00-00 00:01am ZZZ  
  +* `case.md`  
  +* [https\://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk](https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W11 of PD-005: a style or a link taken off words)
  ```

  The edit made in the file:

  ```text
  - Alpha line one
  + Alpha line uno
  ```

  What md2gdoc wrote to the file:

  ```text
  - * md2gdoc sync last change: 0000-00-00 00:00am ZZZ
  + * md2gdoc sync last change: 0000-00-00 00:01am ZZZ
  ```

  The export:

  ```text
  - Alpha line one  
  - beta line two
  + Alpha line uno beta line two
  - * md2gdoc sync last change: 0000-00-00 00:00am ZZZ  
  + * md2gdoc sync last change: 0000-00-00 00:01am ZZZ  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  - * md2gdoc sync last change: 0000-00-00 00:01am ZZZ
  + * md2gdoc sync last change: 0000-00-00 00:04am ZZZ
  ```


## M6: the take-over of a Doc release 0.1.0's rules made

Asked: The take-over (R9) live: a Doc release 0.1.0's rules made, with two comments on it, synced with TAKE_OVER on: the
whole replace announced, the comments carried, the state of rules 2, then a Doc edit carried. PA-001, CB-001, TL-001,
TB-001.

Measured: 4 measurements, each on two Docs; the two runs differ in 3: M6 CB-001, M6 TL-001, M6 TB-001. The file is
[item-M6.json](item-M6.json).

**M6 PA-001** (input from cases.py, PA-001; the two runs agree byte for byte):

- What PD-005 says the run does: R9: the announced whole replace, the two comments carried, the state of rules 2.
- **init**: md2gdoc's own `init`, exit 0.
- **two comments**: two comments put on the Doc by the API (`insertComment`), on `Para before` and on `after the block`.
  On `Para before`: put. On `after the block`: put.
- **take-over**: `md2gdoc sync` with `TAKE_OVER` on, on the state of rules 1 `init` wrote: both sides in sync, so R9's
  take-over. Exit 0; the way: whole replace (the take-over of a Doc release A wrote (PD-005, R9), from case.md as
  written; its 2 open comments are written again where their words still stand); the closing check: not run: no requests
  sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: the take-over of a Doc release A wrote (PD-005, R9), from case.md as written; its 2 open 
      comments are written again where their words still stand
  in sync; taken over: https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk written again from case.md as written, 2 comments carried, and case.md.gdoc.json now of rules 2
  ```

  The export:

  ```text
  - Alpha line one  
  - beta line two
  + Alpha line one beta line two
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  - * md2gdoc sync last change: 0000-00-00 00:00am ZZZ
  + * md2gdoc sync last change: 0000-00-00 00:05am ZZZ
  ```


**M6 CB-001** (input from cases.py, CB-001; THE TWO RUNS DIFFER, in 20 places, the first
`/steps[0]/documents.get, the tabs form/comments[0]/commentId: differs from character 7 (le`; run C equals run A: True,
run B: False):

- What PD-005 says the run does: R9: the announced whole replace, the two comments carried, the state of rules 2.
- **init**: md2gdoc's own `init`, exit 0.
- **two comments**: two comments put on the Doc by the API (`insertComment`), on `Para before` and on `after the block`.
  On `Para before`: put. On `after the block`: put.
- **take-over**: `md2gdoc sync` with `TAKE_OVER` on, on the state of rules 1 `init` wrote: both sides in sync, so R9's
  take-over. Exit 0; the way: whole replace (the take-over of a Doc release A wrote (PD-005, R9), from case.md as
  written; its 2 open comments are written again where their words still stand); the closing check: not run: no requests
  sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: the take-over of a Doc release A wrote (PD-005, R9), from case.md as written; its 2 open 
      comments are written again where their words still stand
  in sync; taken over: https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk written again from case.md as written, 2 comments carried, and case.md.gdoc.json now of rules 2
  ```

  The export:

  ````text
  - `alpha = 1`  
  - `beta = 2`  
  - `gamma = 3`
  + ```py
  + alpha = 1
  + beta = 2
  + gamma = 3
  + ```
  - * https\://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk
  + * [https\://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk](https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk)
  ````

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  - * md2gdoc sync last change: 0000-00-00 00:00am ZZZ
  + * md2gdoc sync last change: 0000-00-00 00:05am ZZZ
  ```


**M6 TL-001** (input from cases.py, TL-001; THE TWO RUNS DIFFER, in 22 places, the first
`/steps[0]/documents.get, the tabs form/tabs[0]/documentTab/commentAnchors/OBJECT_3/ranges[`; run C equals run A: True,
run B: False):

- What PD-005 says the run does: R9: the announced whole replace, the two comments carried, the state of rules 2.
- **init**: md2gdoc's own `init`, exit 0.
- **two comments**: two comments put on the Doc by the API (`insertComment`), on `Para before` and on `after the block`.
  On `Para before`: put. On `after the block`: put.
- **take-over**: `md2gdoc sync` with `TAKE_OVER` on, on the state of rules 1 `init` wrote: both sides in sync, so R9's
  take-over. Exit 0; the way: whole replace (the take-over of a Doc release A wrote (PD-005, R9), from case.md as
  written; its 2 open comments are written again where their words still stand); the closing check: not run: no requests
  sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: the take-over of a Doc release A wrote (PD-005, R9), from case.md as written; its 2 open 
      comments are written again where their words still stand
  in sync; taken over: https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk written again from case.md as written, 2 comments carried, and case.md.gdoc.json now of rules 2
  ```

  The export:

  ```text
  - * https\://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk
  + * [https\://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk](https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk)
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  - * md2gdoc sync last change: 0000-00-00 00:00am ZZZ
  + * md2gdoc sync last change: 0000-00-00 00:05am ZZZ
  ```


**M6 TB-001** (input from cases.py, TB-001; THE TWO RUNS DIFFER, in 20 places, the first
`/steps[0]/documents.get, the tabs form/comments[0]/commentId: differs from character 7 (le`; run C equals run A: False,
run B: False):

- What PD-005 says the run does: R9: the announced whole replace, the two comments carried, the state of rules 2.
- **init**: md2gdoc's own `init`, exit 0.
- **two comments**: two comments put on the Doc by the API (`insertComment`), on `Para before` and on `after the block`.
  On `Para before`: put. On `after the block`: put.
- **take-over**: `md2gdoc sync` with `TAKE_OVER` on, on the state of rules 1 `init` wrote: both sides in sync, so R9's
  take-over. Exit 0; the way: whole replace (the take-over of a Doc release A wrote (PD-005, R9), from case.md as
  written; its 2 open comments are written again where their words still stand); the closing check: not run: no requests
  sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: the take-over of a Doc release A wrote (PD-005, R9), from case.md as written; its 2 open 
      comments are written again where their words still stand
  in sync; taken over: https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk written again from case.md as written, 2 comments carried, and case.md.gdoc.json now of rules 2
  ```

  The export:

  ```text
  - * https\://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk
  + * [https\://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk](https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk)
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  - * md2gdoc sync last change: 0000-00-00 00:00am ZZZ
  + * md2gdoc sync last change: 0000-00-00 00:05am ZZZ
  ```


## D3: front matter

Asked: Front matter: each of FM-001's file edits of its front matter (F01, F03, F05, F07, F11, F37) synced with
md2gdoc's writer: the announced whole replace; read back the export, the second sync quiet, then a word of
`Para after the block.` changed in the Doc and synced.

Measured: 6 measurements, each on two Docs; the two runs agree in all 6. The file is [item-D3.json](item-D3.json).

**D3 FM-001 F01** (input from cases.py, FM-001; the edit the record's; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace (D3); the second sync quiet; the Doc's edit carried, no
  conflict.
- Offline, the model of a Doc syncs the first file edit by: whole replace (a change the Doc holds beyond the words and
  no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading))); run
  A matches it in the way, the file and the export.
- **write**: FM-001's file edit F01 of its front matter (change a word), then `md2gdoc sync`. Exit 0; the way: whole
  replace (a change the Doc holds beyond the words and no request writes (the front matter, which Google's import reads
  as markdown (FM-001 raw: a rule and a heading))); the closing check: not run: no requests sent; the Doc reads as the
  file after: no.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (the front matter, which 
      Google's import reads as markdown (FM-001 raw: a rule and a heading))
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading)))
  ```

  The edit made in the file:

  ```text
  - title: Alpha title
  + title: CHANGED title
  ```

  The export:

  ```text
  - ## **title: Alpha title tags: beta**
  + ## **title: CHANGED title tags: beta**
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D3 FM-001 F03** (input from cases.py, FM-001; the edit the record's; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace (D3); the second sync quiet; the Doc's edit carried, no
  conflict.
- Offline, the model of a Doc syncs the first file edit by: whole replace (a change the Doc holds beyond the words and
  no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading))); run
  A matches it in the way, the file and the export.
- **write**: FM-001's file edit F03 of its front matter (add a line after a front matter line), then `md2gdoc sync`.
  Exit 0; the way: whole replace (a change the Doc holds beyond the words and no request writes (the front matter, which
  Google's import reads as markdown (FM-001 raw: a rule and a heading))); the closing check: not run: no requests sent;
  the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (the front matter, which 
      Google's import reads as markdown (FM-001 raw: a rule and a heading))
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading)))
  ```

  The edit made in the file:

  ```text
  + extra: ADDEDLINE
  ```

  The export:

  ```text
  - ## **title: Alpha title tags: beta**
  + ## **title: Alpha title extra: ADDEDLINE tags: beta**
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D3 FM-001 F05** (input from cases.py, FM-001; the edit the record's; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace (D3); the second sync quiet; the Doc's edit carried, no
  conflict.
- Offline, the model of a Doc syncs the first file edit by: whole replace (a change the Doc holds beyond the words and
  no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading))); run
  A matches it in the way, the file and the export.
- **write**: FM-001's file edit F05 of its front matter (delete a front matter line), then `md2gdoc sync`. Exit 0; the
  way: whole replace (a change the Doc holds beyond the words and no request writes (the front matter, which Google's
  import reads as markdown (FM-001 raw: a rule and a heading))); the closing check: not run: no requests sent; the Doc
  reads as the file after: no.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (the front matter, which 
      Google's import reads as markdown (FM-001 raw: a rule and a heading))
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading)))
  ```

  The edit made in the file:

  ```text
  - title: Alpha title
  ```

  The export:

  ```text
  - ## **title: Alpha title tags: beta**
  + ## **tags: beta**
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D3 FM-001 F07** (input from cases.py, FM-001; the edit the record's; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace (D3); the second sync quiet; the Doc's edit carried, no
  conflict.
- Offline, the model of a Doc syncs the first file edit by: whole replace (a change the Doc holds beyond the words and
  no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading))); run
  A matches it in the way, the file and the export.
- **write**: FM-001's file edit F07 of its front matter (join a front matter line to the next line, which holds text and
  is no fence line), then `md2gdoc sync`. Exit 0; the way: whole replace (a change the Doc holds beyond the words and no
  request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading))); the
  closing check: not run: no requests sent; the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (the front matter, which 
      Google's import reads as markdown (FM-001 raw: a rule and a heading))
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading)))
  ```

  The edit made in the file:

  ```text
  - title: Alpha title
  - tags: beta
  + title: Alpha titletags: beta
  ```

  The export:

  ```text
  - ## **title: Alpha title tags: beta**
  + ## **title: Alpha titletags: beta**
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D3 FM-001 F11** (input from cases.py, FM-001; the edit the record's; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace (D3); the second sync quiet; the Doc's edit carried, no
  conflict.
- Offline, the model of a Doc syncs the first file edit by: whole replace (a change the Doc holds beyond the words and
  no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading))); run
  A matches it in the way, the file and the export.
- **write**: FM-001's file edit F11 of its front matter (a line after the last front matter line that holds text), then
  `md2gdoc sync`. Exit 0; the way: whole replace (a change the Doc holds beyond the words and no request writes (the
  front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading))); the closing check: not
  run: no requests sent; the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (the front matter, which 
      Google's import reads as markdown (FM-001 raw: a rule and a heading))
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading)))
  ```

  The edit made in the file:

  ```text
  + more: LASTADDED
  ```

  The export:

  ```text
  - ## **title: Alpha title tags: beta**
  + ## **title: Alpha title tags: beta more: LASTADDED**
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D3 FM-001 F37** (input from cases.py, FM-001; the edit the record's; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace (D3); the second sync quiet; the Doc's edit carried, no
  conflict.
- Offline, the model of a Doc syncs the first file edit by: whole replace (a change the Doc holds beyond the words and
  no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading))); run
  A matches it in the way, the file and the export.
- **write**: FM-001's file edit F37 of its front matter (a front matter line and the line after it change places), then
  `md2gdoc sync`. Exit 0; the way: whole replace (a change the Doc holds beyond the words and no request writes (the
  front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading))); the closing check: not
  run: no requests sent; the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (the front matter, which 
      Google's import reads as markdown (FM-001 raw: a rule and a heading))
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (the front matter, which Google's import reads as markdown (FM-001 raw: a rule and a heading)))
  ```

  The edit made in the file:

  ```text
  + tags: beta
  - tags: beta
  ```

  The export:

  ```text
  - ## **title: Alpha title tags: beta**
  + ## **tags: beta title: Alpha title**
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


## W10: a tick in the file against a word in the Doc

Asked: TL-001: a box ticked in the file and a word changed in the same item in the Doc, one sync (F62 on a task line).
Read back: the conflict md2gdoc writes, then each of the three answers synced.

Measured: 3 measurements, each on two Docs; the two runs agree in all 3. The file is [item-W10.json](item-W10.json).

**W10 the file's side** (input from cases.py, TL-001; the two runs agree byte for byte):

- What PD-005 says the run does: a conflict, exit 2, the file marked; the answer then synced.
- **Doc edit**: `task` of `Alpha task one` made `Edited` in the Doc by the API, one batch. Applied.

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [ ] Alpha Edited one  
  ```

- **tick**: `- [ ] Alpha task one` ticked in the file, `- [x]`, then `md2gdoc sync`: both sides changed the one item
  (F62 on a task line). Exit 2; the way: conflict (conflict: 1 place; wrote both versions to case.md between <<<<<<<
  api-edited and >>>>>>> hand-edited; nothing pushed. Remove the markers, keeping the lines you want, and sync again);
  the closing check: not run: no requests sent; the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  conflict: 1 place; wrote both versions to case.md between <<<<<<< api-edited and >>>>>>> hand-edited; nothing pushed. 
      Remove the markers, keeping the lines you want, and sync again
  ```

  The edit made in the file:

  ```text
  - - [ ] Alpha task one
  + - [x] Alpha task one
  ```

  What md2gdoc wrote to the file:

  ```text
  + <<<<<<< api-edited
  + =======
  + - [ ] Alpha Edited one
  + >>>>>>> hand-edited
  ```

- **answer**: each conflict answered in the file with the file's side, the markers gone, then `md2gdoc sync`. Exit 0;
  the way: literal; 2 requests in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - <<<<<<< api-edited
  - =======
  - - [ ] Alpha Edited one
  - >>>>>>> hand-edited
  ```

  The export:

  ```text
  - - [ ] Alpha Edited one  
  + - [ ] \[x\] Alpha task one  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Altered`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Altered.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Altered`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Altered.
  ```


**W10 the Doc's side** (input from cases.py, TL-001; the two runs agree byte for byte):

- What PD-005 says the run does: a conflict, exit 2, the file marked; the answer then synced.
- **Doc edit**: `task` of `Alpha task one` made `Edited` in the Doc by the API, one batch. Applied.

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [ ] Alpha Edited one  
  ```

- **tick**: `- [ ] Alpha task one` ticked in the file, `- [x]`, then `md2gdoc sync`: both sides changed the one item
  (F62 on a task line). Exit 2; the way: conflict (conflict: 1 place; wrote both versions to case.md between <<<<<<<
  api-edited and >>>>>>> hand-edited; nothing pushed. Remove the markers, keeping the lines you want, and sync again);
  the closing check: not run: no requests sent; the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  conflict: 1 place; wrote both versions to case.md between <<<<<<< api-edited and >>>>>>> hand-edited; nothing pushed. 
      Remove the markers, keeping the lines you want, and sync again
  ```

  The edit made in the file:

  ```text
  - - [ ] Alpha task one
  + - [x] Alpha task one
  ```

  What md2gdoc wrote to the file:

  ```text
  + <<<<<<< api-edited
  + =======
  + - [ ] Alpha Edited one
  + >>>>>>> hand-edited
  ```

- **answer**: each conflict answered in the file with the Doc's side, the markers gone, then `md2gdoc sync`. Exit 0; the
  way: nothing written; the closing check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  - <<<<<<< api-edited
  - - [x] Alpha task one
  - =======
  - >>>>>>> hand-edited
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Altered`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Altered.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Altered`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Altered.
  ```


**W10 a third text** (input from cases.py, TL-001; the two runs agree byte for byte):

- What PD-005 says the run does: a conflict, exit 2, the file marked; the answer then synced.
- **Doc edit**: `task` of `Alpha task one` made `Edited` in the Doc by the API, one batch. Applied.

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [ ] Alpha Edited one  
  ```

- **tick**: `- [ ] Alpha task one` ticked in the file, `- [x]`, then `md2gdoc sync`: both sides changed the one item
  (F62 on a task line). Exit 2; the way: conflict (conflict: 1 place; wrote both versions to case.md between <<<<<<<
  api-edited and >>>>>>> hand-edited; nothing pushed. Remove the markers, keeping the lines you want, and sync again);
  the closing check: not run: no requests sent; the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  conflict: 1 place; wrote both versions to case.md between <<<<<<< api-edited and >>>>>>> hand-edited; nothing pushed. 
      Remove the markers, keeping the lines you want, and sync again
  ```

  The edit made in the file:

  ```text
  - - [ ] Alpha task one
  + - [x] Alpha task one
  ```

  What md2gdoc wrote to the file:

  ```text
  + <<<<<<< api-edited
  + =======
  + - [ ] Alpha Edited one
  + >>>>>>> hand-edited
  ```

- **answer**: each conflict answered in the file with a third text, the markers gone, then `md2gdoc sync`. Exit 0; the
  way: literal; 2 requests in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - <<<<<<< api-edited
  - - [x] Alpha task one
  - =======
  - - [ ] Alpha Edited one
  - >>>>>>> hand-edited
  + - [x] Alpha third one
  ```

  The export:

  ```text
  - - [ ] Alpha Edited one  
  + - [ ] \[x\] Alpha third one  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Altered`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Altered.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Altered`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Altered.
  ```


## D8b: a blank line between a bullet item and a box item, added and taken out

Asked: D8 part (b): the blank line added and taken out in the file and synced (today the announced whole replace, "a
blank line between two items"): read back the export. Files: `* a\n\n* [ ] b`, `* a\n* [ ] b`, `+ a\n\n+ [ ] b`,
`1. a\n\n2. [ ] b` and `* [ ] a\n\n* b`.

Measured: 10 measurements, each on two Docs; the two runs agree in all 10. The file is [item-D8b.json](item-D8b.json).

**D8 (b) 1 the blank line taken out** (input from live.py: the file b2-live's D8 names, between the two paragraphs every
case has; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, a blank line between two items (`held`'s "apart").
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the blank line between the two items taken out in the file, then `md2gdoc sync`. Exit 0; the way: whole
  replace (a change the Doc holds beyond the words and no request writes (a blank line between two items)); the closing
  check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (a blank line between two 
      items)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (a blank line between two items))
  ```

  The edit made in the file:

  ```text
  - 
  ```

  The export:

  ```text
  -     
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D8 (b) 1 the blank line added** (input from live.py: the file b2-live's D8 names, between the two paragraphs every
case has, its blank line toggled; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, a blank line between two items (`held`'s "apart").
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the blank line between the two items added in the file, then `md2gdoc sync`. Exit 0; the way: whole replace
  (a change the Doc holds beyond the words and no request writes (a blank line between two items)); the closing check:
  not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (a blank line between two 
      items)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (a blank line between two items))
  ```

  The edit made in the file:

  ```text
  + 
  ```

  The export:

  ```text
  +     
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D8 (b) 2 the blank line added** (input from live.py: the file b2-live's D8 names, between the two paragraphs every
case has; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, a blank line between two items (`held`'s "apart").
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the blank line between the two items added in the file, then `md2gdoc sync`. Exit 0; the way: whole replace
  (a change the Doc holds beyond the words and no request writes (a blank line between two items)); the closing check:
  not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (a blank line between two 
      items)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (a blank line between two items))
  ```

  The edit made in the file:

  ```text
  + 
  ```

  The export:

  ```text
  +     
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D8 (b) 2 the blank line taken out** (input from live.py: the file b2-live's D8 names, between the two paragraphs every
case has, its blank line toggled; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, a blank line between two items (`held`'s "apart").
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the blank line between the two items taken out in the file, then `md2gdoc sync`. Exit 0; the way: whole
  replace (a change the Doc holds beyond the words and no request writes (a blank line between two items)); the closing
  check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (a blank line between two 
      items)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (a blank line between two items))
  ```

  The edit made in the file:

  ```text
  - 
  ```

  The export:

  ```text
  -     
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D8 (b) 3 the blank line taken out** (input from live.py: the file b2-live's D8 names, between the two paragraphs every
case has; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, a blank line between two items (`held`'s "apart").
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the blank line between the two items taken out in the file, then `md2gdoc sync`. Exit 0; the way: whole
  replace (a change the Doc holds beyond the words and no request writes (a blank line between two items)); the closing
  check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (a blank line between two 
      items)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (a blank line between two items))
  ```

  The edit made in the file:

  ```text
  - 
  ```

  The export:

  ```text
  -     
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D8 (b) 3 the blank line added** (input from live.py: the file b2-live's D8 names, between the two paragraphs every
case has, its blank line toggled; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, a blank line between two items (`held`'s "apart").
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the blank line between the two items added in the file, then `md2gdoc sync`. Exit 0; the way: whole replace
  (a change the Doc holds beyond the words and no request writes (a blank line between two items)); the closing check:
  not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (a blank line between two 
      items)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (a blank line between two items))
  ```

  The edit made in the file:

  ```text
  + 
  ```

  The export:

  ```text
  +     
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D8 (b) 4 the blank line taken out** (input from live.py: the file b2-live's D8 names, between the two paragraphs every
case has; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, a blank line between two items (`held`'s "apart").
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the blank line between the two items taken out in the file, then `md2gdoc sync`. Exit 0; the way: whole
  replace (a change the Doc holds beyond the words and no request writes (a blank line between two items)); the closing
  check: not run: no requests sent; the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (a blank line between two 
      items)
  the Doc reads otherwise than the file after Google's import; `pull --force` would write it back (docs/features.md 
      lists what the converter loses):
  --- case.md (sent)
  +++ case.md (Doc)
  @@ -1,6 +1,6 @@
   Para before the block.
  -1. a
  -2. [ ] b
  +1. a  
  +- [ ] b
  -Para after the block.
  +Para after the block.
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (a blank line between two items))
  ```

  The edit made in the file:

  ```text
  - 
  ```

  The export:

  ```text
  -      
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D8 (b) 4 the blank line added** (input from live.py: the file b2-live's D8 names, between the two paragraphs every
case has, its blank line toggled; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, a blank line between two items (`held`'s "apart").
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the blank line between the two items added in the file, then `md2gdoc sync`. Exit 0; the way: whole replace
  (a change the Doc holds beyond the words and no request writes (a blank line between two items)); the closing check:
  not run: no requests sent; the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (a blank line between two 
      items)
  the Doc reads otherwise than the file after Google's import; `pull --force` would write it back (docs/features.md 
      lists what the converter loses):
  --- case.md (sent)
  +++ case.md (Doc)
  @@ -1,7 +1,7 @@
   Para before the block.
  -1. a
  +1. a  
  +     
  +- [ ] b
  -2. [ ] b
  -
  -Para after the block.
  +Para after the block.
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (a blank line between two items))
  ```

  The edit made in the file:

  ```text
  + 
  ```

  The export:

  ```text
  +      
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D8 (b) 5 the blank line taken out** (input from live.py: the file b2-live's D8 names, between the two paragraphs every
case has; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, a blank line between two items (`held`'s "apart").
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the blank line between the two items taken out in the file, then `md2gdoc sync`. Exit 0; the way: whole
  replace (a change the Doc holds beyond the words and no request writes (a blank line between two items)); the closing
  check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (a blank line between two 
      items)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (a blank line between two items))
  ```

  The edit made in the file:

  ```text
  - 
  ```

  The export:

  ```text
  -     
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D8 (b) 5 the blank line added** (input from live.py: the file b2-live's D8 names, between the two paragraphs every
case has, its blank line toggled; the two runs agree byte for byte):

- What PD-005 says the run does: the announced whole replace, a blank line between two items (`held`'s "apart").
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the blank line between the two items added in the file, then `md2gdoc sync`. Exit 0; the way: whole replace
  (a change the Doc holds beyond the words and no request writes (a blank line between two items)); the closing check:
  not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (a blank line between two 
      items)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (a blank line between two items))
  ```

  The edit made in the file:

  ```text
  + 
  ```

  The export:

  ```text
  +     
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


## D1: white space the reading folds, and the classes of an insert

Asked: A file of a paragraph for each white space the reading folds, imported, then one changed to a plain space;
insertText of `a\tb`, `a\u00a0b` and `a  b` in a paragraph's words, then a word beside each changed in the file and
synced; one insert of each class of character inside a paragraph and at a paragraph's and an item's end, and as a new
paragraph and a new item.

Measured: 5 measurements, each on two Docs; the two runs agree in all 5. The file is [item-D1.json](item-D1.json).

**D1 (a) imported** (input from live.py: a paragraph for each white space the reading folds, `Q01` to `Q12`, between the
two paragraphs every case has; the two runs agree byte for byte):

- The import: the model's import gives another Doc and another export.

  The export:

  ```text
  Para before the block.
  
  Q01 ab
  
  Q02 ab
  
  Q03 a b
  
  Q04 a b
  
  Q05 a b a b a b a b a b a b a b a b a b a b a b
  
  Q06 a b
  
  Q07 a b
  
  Q08 a　b
  
  Q09 a b
  
  Q10 a	  
  b
  
  Q11 `a  b`
  
  Q12 `a b`
  
  Para after the block.
  ```

  The Doc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  "Q01 ab\n"
  "\n"
  "Q02 a\u0085b\n"
  "\n"
  "Q03 a\u2028b\n"
  "\n"
  "Q04 a\u2029b\n"
  "\n"
  "Q05 a\u2003b a\u2000b a\u2001b a\u2002b a\u2004b a\u2005b a\u2006b a\u2007b a\u2008b a\u2009b a\u200ab\n"
  "\n"
  "Q06 a\u202fb\n"
  "\n"
  "Q07 a\u205fb\n"
  "\n"
  "Q08 a\u3000b\n"
  "\n"
  "Q09 a\u1680b\n"
  "\n"
  "Q10 a\t\u000bb\n"
  "\n"
  "Q11 "{foregroundColor,Roboto Mono}"a  b""\n"
  "\n"
  "Q12 "{foregroundColor,Roboto Mono}"a b""\n"
  "\n"
  "Para after the block.\n"
  ```


**D1 (a) U+2003 made a plain space** (input from live.py: the file of D1 (a); the two runs agree byte for byte):

- What PD-005 says the run does: nothing written where Google folds U+2003 to a space; else the announced whole replace.
- Offline, the model of a Doc syncs the first file edit by: not modelled: the model's import makes no Doc of the file;
  run A matches it in the way, the file and the export.
- **write**: the U+2003 of `Q05` made a plain space in the file, then `md2gdoc sync`. Exit 0; the way: whole replace (a
  change the Doc holds beyond the words and no request writes (white space the reading folds: a tab, a non-breaking
  space, a run of spaces)); the closing check: not run: no requests sent; the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a change the Doc holds beyond the words and no request writes (white space the reading 
      folds: a tab, a non-breaking space, a run of spaces)
  the Doc reads otherwise than the file after Google's import; `pull --force` would write it back (docs/features.md 
      lists what the converter loses):
  --- case.md (sent)
  +++ case.md (Doc)
  @@ -1,7 +1,6 @@
   Para before the block.
  -Q01 a-b
  +Q01 ab
   Q02 a b
  @@ -22,12 +21,11 @@
   Q09 a b
  -Q10 a	\
  +Q10 a	  
   b
   Q11 `a  b`
  -Q12 `a
  -b`
  +Q12 `a b`
  -Para after the block.
  +Para after the block.
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a change the Doc holds beyond the words and no request writes (white space the reading folds: a tab, a non-breaking space, a run of spaces))
  ```

  The edit made in the file:

  ```text
  - Q05 a b a b a b a b a b a b a b a b a b a b a b
  + Q05 a b a b a b a b a b a b a b a b a b a b a b
  ```

  The export:

  ```text
  - Q05 a b a b a b a b a b a b a b a b a b a b a b
  + Q05 a b a b a b a b a b a b a b a b a b a b a b
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: no; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D1 (b) a tab, a non-breaking space and two spaces by insertText, then a word beside each** (input from cases.py,
PA-001; the two runs agree byte for byte):

- What PD-005 says the run does: requests that keep each white space (WRITTEN_WHITE), or the announced whole replace by
  `_insert_classes`; the closing check passes.
- **insert**: `insertText` of ` one\ttwo three\u00a0four five  six` at the end of `Para before the block.`, one batch;
  the file then holds the same words, and the state is made again from the settled read. Applied. The state was made
  again from the read after it.

  The export:

  ```text
  - Para before the block.
  + Para before the block. one	two three four five  six
  ```

- **write**: a word beside each changed in the file, `two` made `deux`, `four` made `quatre`, `six` made `sept`, then
  `md2gdoc sync`. Exit 0; the way: whole replace (a request no recorded case proves on the model of a Doc (insertText w
  nbsp,spaces on a para paragraph, end, between plain and edge), until a live run measures it); the closing check: not
  run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a request no recorded case proves on the model of a Doc (insertText w nbsp,spaces on a 
      para paragraph, end, between plain and edge), until a live run measures it
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a request no recorded case proves on the model of a Doc (insertText w nbsp,spaces on a para paragraph, end, between plain and edge), until a live run measures it)
  ```

  The edit made in the file:

  ```text
  - Para before the block.
  + Para before the block. one	deux three quatre five  sept
  ```

  The export:

  ```text
  - Para before the block. one	two three four five  six
  + Para before the block. one	deux three quatre five  sept
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D1 (c) the classes inside a paragraph and at the ends** (input from live.py: a heading, twelve paragraphs
`P01 alpha beta.` and a list of twelve items `I01 alpha beta`; the two runs agree byte for byte):

- **inserts**: one batch of `insertText`: each class (punctuation, letters beyond ASCII, a combining mark, U+1F600, a
  joiner sequence, FR's two indicators, a format character, symbols, a tab, a non-breaking space, two spaces, U+2003),
  after a space, inside paragraph Pn after `alpha`, at Pn's end and at item In's end, the last place first. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - P01 alpha beta.
  + P01 alpha a, b; c: d\! e? f' g" (h) / i beta. a, b; c: d\! e? f' g" (h) / i
  - P02 alpha beta.
  + P02 alpha café naïve beta. café naïve
  - P03 alpha beta.
  + P03 alpha é beta. é
  - P04 alpha beta.
  + P04 alpha 😀 beta. 😀
  - P05 alpha beta.
  + P05 alpha 👨‍👩 beta. 👨‍👩
  - P06 alpha beta.
  + P06 alpha 🇫🇷 beta. 🇫🇷
  - P07 alpha beta.
  + P07 alpha zw​sp beta. zw​sp
  - P08 alpha beta.
  + P08 alpha € © beta. € ©
  - P09 alpha beta.
  + P09 alpha a	b beta. a	b
  - P10 alpha beta.
  + P10 alpha a b beta. a b
  - P11 alpha beta.
  + P11 alpha a  b beta. a  b
  - P12 alpha beta.
  + P12 alpha a b beta. a b
  - * I01 alpha beta  
  - * I02 alpha beta  
  - * I03 alpha beta  
  - * I04 alpha beta  
  - * I05 alpha beta  
  - * I06 alpha beta  
  - * I07 alpha beta  
  - * I08 alpha beta  
  - * I09 alpha beta  
  - * I10 alpha beta  
  - * I11 alpha beta  
  - * I12 alpha beta
  + * I01 alpha beta a, b; c: d\! e? f' g" (h) / i  
  + * I02 alpha beta café naïve  
  + * I03 alpha beta é  
  + * I04 alpha beta 😀  
  + * I05 alpha beta 👨‍👩  
  + * I06 alpha beta 🇫🇷  
  + * I07 alpha beta zw​sp  
  + * I08 alpha beta € ©  
  + * I09 alpha beta a	b  
  + * I10 alpha beta a b  
  + * I11 alpha beta a  b  
  + * I12 alpha beta a b
  ```

  The Doc's paragraphs:

  ```text
  - "P01 alpha beta.\n"
  + "P01 alpha a, b; c: d! e? f' g\" (h) / i beta. a, b; c: d! e? f' g\" (h) / i\n"
  - "P02 alpha beta.\n"
  + "P02 alpha caf\u00e9 na\u00efve beta. caf\u00e9 na\u00efve\n"
  - "P03 alpha beta.\n"
  + "P03 alpha e\u0301 beta. e\u0301\n"
  - "P04 alpha beta.\n"
  + "P04 alpha \ud83d\ude00 beta. \ud83d\ude00\n"
  - "P05 alpha beta.\n"
  + "P05 alpha \ud83d\udc68\u200d\ud83d\udc69 beta. \ud83d\udc68\u200d\ud83d\udc69\n"
  - "P06 alpha beta.\n"
  + "P06 alpha \ud83c\uddeb\ud83c\uddf7 beta. \ud83c\uddeb\ud83c\uddf7\n"
  - "P07 alpha beta.\n"
  + "P07 alpha zw\u200bsp beta. zw\u200bsp\n"
  - "P08 alpha beta.\n"
  + "P08 alpha \u20ac \u00a9 beta. \u20ac \u00a9\n"
  - "P09 alpha beta.\n"
  + "P09 alpha a\tb beta. a\tb\n"
  - "P10 alpha beta.\n"
  + "P10 alpha a\u00a0b beta. a\u00a0b\n"
  - "P11 alpha beta.\n"
  + "P11 alpha a  b beta. a  b\n"
  - "P12 alpha beta.\n"
  + "P12 alpha a\u2003b beta. a\u2003b\n"
  - bullet(●) "I01 alpha beta\n"
  - bullet(●) "I02 alpha beta\n"
  - bullet(●) "I03 alpha beta\n"
  - bullet(●) "I04 alpha beta\n"
  - bullet(●) "I05 alpha beta\n"
  - bullet(●) "I06 alpha beta\n"
  - bullet(●) "I07 alpha beta\n"
  - bullet(●) "I08 alpha beta\n"
  - bullet(●) "I09 alpha beta\n"
  - bullet(●) "I10 alpha beta\n"
  - bullet(●) "I11 alpha beta\n"
  - bullet(●) "I12 alpha beta\n"
  + bullet(●) "I01 alpha beta a, b; c: d! e? f' g\" (h) / i\n"
  + bullet(●) "I02 alpha beta caf\u00e9 na\u00efve\n"
  + bullet(●) "I03 alpha beta e\u0301\n"
  + bullet(●) "I04 alpha beta \ud83d\ude00\n"
  + bullet(●) "I05 alpha beta \ud83d\udc68\u200d\ud83d\udc69\n"
  + bullet(●) "I06 alpha beta \ud83c\uddeb\ud83c\uddf7\n"
  + bullet(●) "I07 alpha beta zw\u200bsp\n"
  + bullet(●) "I08 alpha beta \u20ac \u00a9\n"
  + bullet(●) "I09 alpha beta a\tb\n"
  + bullet(●) "I10 alpha beta a\u00a0b\n"
  + bullet(●) "I11 alpha beta a  b\n"
  + bullet(●) "I12 alpha beta a\u2003b\n"
  ```


**D1 (d) the classes as a new paragraph and a new item** (input from live.py: the file of D1 (c); the two runs agree
byte for byte):

- **new units**: one batch: each class as a new paragraph after Pn, `insertText` of `\n\n` and the class at Pn's end,
  and as a new item after In, `insertText` of `\n` and the class at In's end then `createParagraphBullets`
  BULLET_DISC_CIRCLE_SQUARE over it, the last place first. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + a, b; c: d\! e? f' g" (h) / i
  + 
  + 
  + café naïve
  + é
  + 
  + 
  + 😀
  + 👨‍👩
  + 
  + 
  + 🇫🇷
  + zw​sp
  + 
  + 
  + € ©
  + a	b
  + 
  + 
  + a b
  + a  b
  + 
  + a b
  + 
  + * a, b; c: d\! e? f' g" (h) / i  
  + * café naïve  
  + * é  
  + * 😀  
  + * 👨‍👩  
  + * 🇫🇷  
  + * zw​sp  
  + * € ©  
  + * a	b  
  + * a b  
  - * I12 alpha beta
  + * a  b  
  + * I12 alpha beta  
  + * a b
  ```

  The Doc's paragraphs:

  ```text
  + "a, b; c: d! e? f' g\" (h) / i\n"
  + "\n"
  + "\n"
  + "caf\u00e9 na\u00efve\n"
  + "e\u0301\n"
  + "\n"
  + "\n"
  + "\ud83d\ude00\n"
  + "\ud83d\udc68\u200d\ud83d\udc69\n"
  + "\n"
  + "\n"
  + "\ud83c\uddeb\ud83c\uddf7\n"
  + "zw\u200bsp\n"
  + "\n"
  + "\n"
  + "\u20ac \u00a9\n"
  + "a\tb\n"
  + "\n"
  + "\n"
  + "a\u00a0b\n"
  + "a  b\n"
  + "\n"
  + "a\u2003b\n"
  + "\n"
  + bullet(●) "a, b; c: d! e? f' g\" (h) / i\n"
  + bullet(●) "caf\u00e9 na\u00efve\n"
  + bullet(●) "e\u0301\n"
  + bullet(●) "\ud83d\ude00\n"
  + bullet(●) "\ud83d\udc68\u200d\ud83d\udc69\n"
  + bullet(●) "\ud83c\uddeb\ud83c\uddf7\n"
  + bullet(●) "zw\u200bsp\n"
  + bullet(●) "\u20ac \u00a9\n"
  + bullet(●) "a\tb\n"
  + bullet(●) "a\u00a0b\n"
  + bullet(●) "a  b\n"
  + bullet(●) "a\u2003b\n"
  ```


## D6: white space first or last in a unit

Asked: A paragraph, a heading, an item, a table cell and a quote. (a) Typed by the API in each, first and last: a
non-breaking space, a tab, two spaces; then a word changed beside each in the file and synced, the second sync quiet.
(b) The same white space in a file imported.

Measured: 3 measurements, each on two Docs; the two runs agree in all 3. The file is [item-D6.json](item-D6.json).

**D6 (a) typed by the API** (input from live.py: a paragraph, a heading, an item, a table and a quote, between the two
paragraphs every case has; the two runs agree byte for byte):

- **typed**: `insertText` of white space first and last in a paragraph, a heading, an item, a cell and a quote:
  `Alpha para words.` a non-breaking space first and a tab last; `Beta heading words` a tab first and two spaces last;
  `Gamma item words` two spaces first and a non-breaking space last; `Cell one` a non-breaking space first and a tab
  last; `Quote words here.` a tab first and two spaces last, one batch, the last place first. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Alpha para words.
  +  Alpha para words.	
  - ## **Beta heading words**
  + ## 	**Beta heading words**  
  - * Gamma item words  
  + *   Gamma item words   
  - | Cell one | Cell two |
  + |  Cell one	 | Cell two |
  - > Quote words here.
  + > 	Quote words here.  
  ```

  The Doc's paragraphs:

  ```text
  - "Alpha para words.\n"
  - HEADING_2 "Beta heading words\n"
  - bullet(●) "Gamma item words\n"
  + "\u00a0Alpha para words.\t\n"
  + HEADING_2 "\tBeta heading words  \n"
  + bullet(●) "  Gamma item words\u00a0\n"
  - cell 1,0: "Cell one\n"
  + cell 1,0: "\u00a0Cell one\t\n"
  - "Quote words here.\n"
  + "\tQuote words here.  \n"
  ```


**D6 (a) typed, then a word beside each changed in the file** (input from live.py: the file of D6 (a); the two runs
agree byte for byte):

- What PD-005 says the run does: requests that keep the Doc's white space at each edge (`_doc_edges`); the second sync
  quiet.
- **typed**: `insertText` of white space first and last in a paragraph, a heading, an item, a cell and a quote:
  `Alpha para words.` a non-breaking space first and a tab last; `Beta heading words` a tab first and two spaces last;
  `Gamma item words` two spaces first and a non-breaking space last; `Cell one` a non-breaking space first and a tab
  last; `Quote words here.` a tab first and two spaces last, one batch; the file unchanged, the state made again from
  the settled read, as a sync that carried the edit leaves it, since the reading drops white space at a unit's edge.
  Applied. The state was made again from the read after it.

  The export:

  ```text
  - Alpha para words.
  +  Alpha para words.	
  - ## **Beta heading words**
  + ## 	**Beta heading words**  
  - * Gamma item words  
  + *   Gamma item words   
  - | Cell one | Cell two |
  + |  Cell one	 | Cell two |
  - > Quote words here.
  + > 	Quote words here.  
  ```

- **write**: the word beside each white space changed in the file: `Alpha para words.` made `Alef para wordz.`,
  `Beta heading words` made `Bet heading wordz`, `Gamma item words` made `Gimel item wordz`, `Cell one` made `Celz onz`,
  `Quote words here.` made `Quotz words herz.`, then `md2gdoc sync`. Exit 0; the way: whole replace (a request no
  recorded case proves on the model of a Doc (deleteContentRange on a cell paragraph, part, between plain and plain),
  until a live run measures it; the Doc holds 7 tab or non-breaking space characters more than the file, which it
  drops); the closing check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a request no recorded case proves on the model of a Doc (deleteContentRange on a cell 
      paragraph, part, between plain and plain), until a live run measures it; the Doc holds 7 tab or non-breaking space
       characters more than the file, which it drops
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a request no recorded case proves on the model of a Doc (deleteContentRange on a cell paragraph, part, between plain and plain), until a live run measures it)
  ```

  The edit made in the file:

  ```text
  - Alpha para words.
  + Alef para wordz.
  - ## Beta heading words
  + ## Bet heading wordz
  - * Gamma item words
  + * Gimel item wordz
  - | Cell one | Cell two |
  + | Celz onz | Cell two |
  - > Quote words here.
  + > Quotz words herz.
  ```

  The export:

  ```text
  -  Alpha para words.	
  + Alef para wordz.
  - ## 	**Beta heading words**  
  + ## **Bet heading wordz**
  - *   Gamma item words   
  + * Gimel item wordz  
  - |  Cell one	 | Cell two |
  + | Celz onz | Cell two |
  - > 	Quote words here.  
  + > Quotz words herz.
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**D6 (b) imported** (input from live.py: the file of D6 (a) with the same white space in it; the two runs agree byte for
byte):

- The import: the model's import gives another Doc and another export.

  The export:

  ```text
  Para before the block.
  
   Alpha para words.
  
  ## **Beta heading words**
  
  * Gamma item words   
  * Delta item words
  
  | Head one | Head two |
  | :---- | :---- |
  |  Cell one | Cell two |
  
  > Quote words here.
  
  Para after the block.
  ```

  The Doc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  " Alpha para words.\n"
  HEADING_2 "Beta heading words\n"
  bullet(●) "Gamma item words \n"
  bullet(●) "Delta item words\n"
  "\n"
  cell 0,0: {bold}"Head one\n"
  cell 0,1: {bold}"Head two\n"
  cell 1,0: " Cell one\n"
  cell 1,1: "Cell two\n"
  "\n"
  "Quote words here.\n"
  "\n"
  "Para after the block.\n"
  ```


## M4: the fuzz's rows on Docs Google imported

Asked: The fuzz's rows on Docs Google imported of generated files: [tests/test_writer.py](../../test_writer.py) ROWS, 
one file per row of the
generator (`a_file`) sent by files.create, one edit each, then the second sync and a Doc edit. A sample: 17 rows x 1
file.

Measured: 15 measurements, each on two Docs; the two runs agree in all 15. The file is [item-M4.json](item-M4.json).

**M4 words in a paragraph, heading, item or cell, file 1** (input from [tests/test_writer.py](../../test_writer.py) 
`a_file` and ROWS, seed
`M4 words in a paragraph, heading, item or cell 0`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A DIFFERS from it in the export after.
- **write**: the fuzz's edit of the row "words in a paragraph, heading, item or cell" made in the file, then
  `md2gdoc sync`. Exit 0; the way: requests; 2 requests in 1 batch; the closing check: passed; the Doc reads as the file
  after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - - Heart❤️ heart❤️
  + - Heart❤️ CHANGED❤️
  ```

  The export:

  ```text
  - - Heart❤️ heart❤️
  + - Heart❤️ CHANGED❤️
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - [kappa](https://example.com/kappa) kappa gamma zeta.
  + [kappa](https://example.com/kappa) Edited gamma zeta.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - [kappa](https://example.com/kappa) kappa gamma zeta.
  + [kappa](https://example.com/kappa) Edited gamma zeta.
  ```


**M4 a style or a link put on words, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and 
ROWS, seed
`M4 a style or a link put on words 0`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the fuzz's edit of the row "a style or a link put on words" made in the file, then `md2gdoc sync`. Exit 0;
  the way: requests; 1 request in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 1 requests
  ```

  The edit made in the file:

  ```text
  - Smile😀 kappa naïve.
  + Smile😀 *kappa* naïve.
  ```

  The export:

  ```text
  - Smile😀 kappa naïve.
  + Smile😀 *kappa* naïve.
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Omega alpha.
  + Edited alpha.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Omega alpha.
  + Edited alpha.
  ```


**M4 a style taken off words, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and ROWS, seed
`M4 a style taken off words 0`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W11 of PD-005: a style or a link taken
  off words); run A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a style taken off words" made in the file, then `md2gdoc sync`. Exit 0; the
  way: whole replace (hole W11 of PD-005: a style or a link taken off words); the closing check: not run: no requests
  sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W11 of PD-005: a style or a link taken off words
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W11 of PD-005: a style or a link taken off words)
  ```

  The edit made in the file:

  ```text
  - > Naïve alpha heart❤️ delta ~~kappa~~.
  + > Naïve alpha heart❤️ delta kappa.
  ```

  The export:

  ```text
  - > Naïve alpha heart❤️ delta ~~kappa~~.
  + > Naïve alpha heart❤️ delta kappa.
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Sigma fam👨‍👩‍👧 alpha5x.
  + Edited fam👨‍👩‍👧 alpha5x.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Sigma fam👨‍👩‍👧 alpha5x.
  + Edited fam👨‍👩‍👧 alpha5x.
  ```


**M4 a code block's lines, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and ROWS, seed
`M4 a code block's lines 0`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (the Doc's paragraphs do not read as its
  export's units (6 units in the export, 5 in the Doc)); run A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a code block's lines" made in the file, then `md2gdoc sync`. Exit 0; the way:
  whole replace (the Doc's paragraphs do not read as its export's units (6 units in the export, 5 in the Doc)); the
  closing check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: the Doc's paragraphs do not read as its export's units (6 units in the export, 5 in the 
      Doc)
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (the Doc's paragraphs do not read as its export's units (6 units in the export, 5 in the Doc))
  ```

  The edit made in the file:

  ```text
  + added = 7
  ```

  The export:

  ```text
  + added = 7
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Smile😀3x café beta fam👨‍👩‍👧.
  + Edited😀3x café beta fam👨‍👩‍👧.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Smile😀3x café beta fam👨‍👩‍👧.
  + Edited😀3x café beta fam👨‍👩‍👧.
  ```


**M4 a unit deleted, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and ROWS, seed `M4 a 
unit deleted 3`; the two
runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W2 of PD-005: a unit deleted between two
  lists, which the export would then show as one); run A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a unit deleted" made in the file, then `md2gdoc sync`. Exit 0; the way: whole
  replace (hole W2 of PD-005: a unit deleted between two lists, which the export would then show as one); the closing
  check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W2 of PD-005: a unit deleted between two lists, which the export would then show as 
      one
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W2 of PD-005: a unit deleted between two lists, which the export would then show as one)
  ```

  The edit made in the file:

  ```text
  - > Theta smile😀 zeta.
  - 
  ```

  The export:

  ```text
  - * Omega alpha gamma
  - 
  - >   
  - > Theta smile😀 zeta.  
  - > 
  - 
  + * Omega alpha gamma  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Heart❤️ fam👨‍👩‍👧 delta delta2x.
  + Edited❤️ fam👨‍👩‍👧 delta delta2x.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Heart❤️ fam👨‍👩‍👧 delta delta2x.
  + Edited❤️ fam👨‍👩‍👧 delta delta2x.
  ```


**M4 a new paragraph after a paragraph or an item, file 1** (input from [tests/test_writer.py](../../test_writer.py) 
`a_file` and ROWS, seed
`M4 a new paragraph after a paragraph or an item 5`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (a request no recorded case proves on the
  model of a Doc (insertText \n\nw astral,mark,symbol on a para paragraph, end, between plain and edge), until a live
  run measures it); run A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a new paragraph after a paragraph or an item" made in the file, then
  `md2gdoc sync`. Exit 0; the way: whole replace (a request no recorded case proves on the model of a Doc (insertText
  \n\nw astral,mark,symbol on a para paragraph, end, between plain and edge), until a live run measures it); the closing
  check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a request no recorded case proves on the model of a Doc (insertText \n\nw 
      astral,mark,symbol on a para paragraph, end, between plain and edge), until a live run measures it
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a request no recorded case proves on the model of a Doc (insertText \n\nw astral,mark,symbol on a para paragraph, end, between plain and edge), until a live run measures it)
  ```

  The edit made in the file:

  ```text
  + 
  + Smile😀8x heart❤️ alpha7x new.
  ```

  The export:

  ```text
  + 
  + Smile😀8x heart❤️ alpha7x new.
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - [gamma](https://example.com/gamma) sigma6x **omega** zeta café.
  + [gamma](https://example.com/gamma) Edited6x **omega** zeta café.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - [gamma](https://example.com/gamma) sigma6x **omega** zeta café.
  + [gamma](https://example.com/gamma) Edited6x **omega** zeta café.
  ```


**M4 a new paragraph after a heading, code, table or rule, file 1** (input from 
[tests/test_writer.py](../../test_writer.py) `a_file` and ROWS,
seed `M4 a new paragraph after a heading, code, table or rule 0`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W2 of PD-005: a row made a para); run A
  matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a new paragraph after a heading, code, table or rule" made in the file, then
  `md2gdoc sync`. Exit 0; the way: whole replace (hole W2 of PD-005: a row made a para); the closing check: not run: no
  requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W2 of PD-005: a row made a para
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W2 of PD-005: a row made a para)
  ```

  The edit made in the file:

  ```text
  + 
  + Gamma flag🇫🇷 beta heart❤️ delta new.
  ```

  The export:

  ```text
  - | Zeta kappa | Flag🇫🇷 gamma |
  + 
  + Gamma flag🇫🇷 beta heart❤️ delta new. \| Zeta kappa \| Flag🇫🇷 gamma \|
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Lambda smile😀 sigma.
  + Edited smile😀 sigma.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Lambda smile😀 sigma.
  + Edited smile😀 sigma.
  ```


**M4 a new paragraph first in the Doc, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and 
ROWS, seed
`M4 a new paragraph first in the Doc 0`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W2 of PD-005: a unit first in the Doc);
  run A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a new paragraph first in the Doc" made in the file, then `md2gdoc sync`. Exit
  0; the way: whole replace (hole W2 of PD-005: a unit first in the Doc); the closing check: not run: no requests sent;
  the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W2 of PD-005: a unit first in the Doc
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W2 of PD-005: a unit first in the Doc)
  ```

  The edit made in the file:

  ```text
  + New first paragraph.
  + 
  ```

  The export:

  ```text
  + New first paragraph.
  + 
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Beta7x zeta sigma theta gamma.
  + Edited7x zeta sigma theta gamma.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Beta7x zeta sigma theta gamma.
  + Edited7x zeta sigma theta gamma.
  ```


**M4 a unit's kind changed, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and ROWS, seed
`M4 a unit's kind changed 0`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the fuzz's edit of the row "a unit's kind changed" made in the file, then `md2gdoc sync`. Exit 0; the way:
  requests; 1 request in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 1 requests
  ```

  The edit made in the file:

  ```text
  - Beta3x omega.
  + ## Beta3x omega.
  ```

  The export:

  ```text
  - Beta3x omega.
  + ## **Beta3x omega.**
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Sigma café1x flag🇫🇷 alpha omega4x.
  + Edited café1x flag🇫🇷 alpha omega4x.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Sigma café1x flag🇫🇷 alpha omega4x.
  + Edited café1x flag🇫🇷 alpha omega4x.
  ```


**M4 an item nested, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and ROWS, seed `M4 an 
item nested 6`; the two
runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W3 of PD-005: an item nested or brought
  out); run A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "an item nested" made in the file, then `md2gdoc sync`. Exit 0; the way: whole
  replace (hole W3 of PD-005: an item nested or brought out); the closing check: not run: no requests sent; the Doc
  reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W3 of PD-005: an item nested or brought out
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W3 of PD-005: an item nested or brought out)
  ```

  The edit made in the file:

  ```text
  - * Smile😀 zeta delta *naïve*  
  +   * Smile😀 zeta delta *naïve*  
  ```

  The export:

  ```text
  - * Smile😀 zeta delta *naïve*  
  +   * Smile😀 zeta delta *naïve*  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Sigma2x zeta heart❤️4x.
  + Edited2x zeta heart❤️4x.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Sigma2x zeta heart❤️4x.
  + Edited2x zeta heart❤️4x.
  ```


**M4 a unit moved, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and ROWS, seed `M4 a unit 
moved 0`; the two runs
agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W2 of PD-005: the Doc's last paragraph
  deleted, a range to the body's end); run A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a unit moved" made in the file, then `md2gdoc sync`. Exit 0; the way: whole
  replace (hole W2 of PD-005: the Doc's last paragraph deleted, a range to the body's end); the closing check: not run:
  no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W2 of PD-005: the Doc's last paragraph deleted, a range to the body's end
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W2 of PD-005: the Doc's last paragraph deleted, a range to the body's end)
  ```

  The edit made in the file:

  ```text
  + 
  + Alpha gamma lambda fam👨‍👩‍👧.
  - Alpha gamma lambda fam👨‍👩‍👧.
  - 
  ```

  The export:

  ```text
  + 
  + Alpha gamma lambda fam👨‍👩‍👧.
  - 
  - Alpha gamma lambda fam👨‍👩‍👧.
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Heart❤️ fam👨‍👩‍👧 theta sigma.
  + Edited❤️ fam👨‍👩‍👧 theta sigma.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Heart❤️ fam👨‍👩‍👧 theta sigma.
  + Edited❤️ fam👨‍👩‍👧 theta sigma.
  ```


**M4 a box ticked, unticked or resolved, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and 
ROWS, seed
`M4 a box ticked, unticked or resolved 6`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (a request no recorded case proves on the
  model of a Doc (an untick of a real tick, its bullet made again: pilot 12 kept the list once and made a new one
  twice), until a live run measures it); run A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a box ticked, unticked or resolved" made in the file, then `md2gdoc sync`. Exit
  0; the way: whole replace (a request no recorded case proves on the model of a Doc (an untick of a real tick, its
  bullet made again: pilot 12 kept the list once and made a new one twice), until a live run measures it); the closing
  check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a request no recorded case proves on the model of a Doc (an untick of a real tick, its 
      bullet made again: pilot 12 kept the list once and made a new one twice), until a live run measures it
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a request no recorded case proves on the model of a Doc (an untick of a real tick, its bullet made again: pilot 12 kept the list once and made a new one twice), until a live run measures it)
  ```

  The edit made in the file:

  ```text
  - - [x] Lambda flag🇫🇷 café flag🇫🇷
  + - [ ] Lambda flag🇫🇷 café flag🇫🇷
  ```

  The export:

  ```text
  - - [x] Lambda flag🇫🇷 café flag🇫🇷
  + - [ ] Lambda flag🇫🇷 café flag🇫🇷
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Kappa kappa1x delta.
  + Edited kappa1x delta.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Kappa kappa1x delta.
  + Edited kappa1x delta.
  ```


**M4 a table row added or deleted, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and ROWS, 
seed
`M4 a table row added or deleted 1`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W5 of PD-005: a table row deleted); run
  A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a table row added or deleted" made in the file, then `md2gdoc sync`. Exit 0;
  the way: whole replace (hole W5 of PD-005: a table row deleted); the closing check: not run: no requests sent; the Doc
  reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W5 of PD-005: a table row deleted
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W5 of PD-005: a table row deleted)
  ```

  The edit made in the file:

  ```text
  - | Gamma sigma | Lambda gamma |
  ```

  The export:

  ```text
  - | Gamma sigma | Lambda gamma |
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Sigma ~~flag🇫🇷1x~~ naïve naïve omega.
  + Edited ~~flag🇫🇷1x~~ naïve naïve omega.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Sigma ~~flag🇫🇷1x~~ naïve naïve omega.
  + Edited ~~flag🇫🇷1x~~ naïve naïve omega.
  ```


**M4 a new code block, rule or quote, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` and 
ROWS, seed
`M4 a new code block, rule or quote 0`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (a new or moved code block, rule or quote (a
  quote): the literal form is not built); run A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a new code block, rule or quote" made in the file, then `md2gdoc sync`. Exit 0;
  the way: whole replace (a new or moved code block, rule or quote (a quote): the literal form is not built); the
  closing check: not run: no requests sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a new or moved code block, rule or quote (a quote): the literal form is not built
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a new or moved code block, rule or quote (a quote): the literal form is not built)
  ```

  The edit made in the file:

  ```text
  + > A new quote.
  + 
  ```

  The export:

  ```text
  + 
  + > A new quote.
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - > A new quote.
  + > A new Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - > A new quote.
  + > A new Edited.
  ```


**M4 a character of several units changed, file 1** (input from [tests/test_writer.py](../../test_writer.py) `a_file` 
and ROWS, seed
`M4 a character of several units changed 0`; the two runs agree byte for byte):

- What PD-005 says the run does: the way the fuzz's model gives (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (a request no recorded case proves on the
  model of a Doc (deleteContentRange on a cell paragraph, part, between plain and plain), until a live run measures it);
  run A matches it in the way, the file and the export.
- **write**: the fuzz's edit of the row "a character of several units changed" made in the file, then `md2gdoc sync`.
  Exit 0; the way: whole replace (a request no recorded case proves on the model of a Doc (deleteContentRange on a cell
  paragraph, part, between plain and plain), until a live run measures it); the closing check: not run: no requests
  sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a request no recorded case proves on the model of a Doc (deleteContentRange on a cell 
      paragraph, part, between plain and plain), until a live run measures it
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a request no recorded case proves on the model of a Doc (deleteContentRange on a cell paragraph, part, between plain and plain), until a live run measures it)
  ```

  The edit made in the file:

  ```text
  - | Heart❤️ heart❤️ | Naïve fam👨‍👩‍👧 | Fam👨‍👩‍👧2x kappa |
  + | Heart❤️ heart❤️ | Naïve fam👨‍👩‍👧 | Fam👨‍👩‍👧2x kappa |
  ```

  The export:

  ```text
  - | Heart❤️ heart❤️ | Naïve fam👨‍👩‍👧 | Fam👨‍👩‍👧2x kappa |
  + | Heart❤️ heart❤️ | Naïve fam👨‍👩‍👧 | Fam👨‍👩‍👧2x kappa |
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, a word of the Doc's last paragraph made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Gamma `sigma` heart❤️4x flag🇫🇷.
  + Edited `sigma` heart❤️4x flag🇫🇷.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Gamma `sigma` heart❤️4x flag🇫🇷.
  + Edited `sigma` heart❤️4x flag🇫🇷.
  ```


**M4 a new list item or box, file 1**: not measured: md2gdoc's `sync` met an answer that may not come again: export:
HTTP 500.

**M4 a new heading, file 1**: not measured: md2gdoc's `sync` met an answer that may not come again: export: no answer
(TimeoutError).

## M5: the record's tool layer through the writer, a first slice

Asked: A sample of the CORE edits, F01 and F03, on PA-001, HD-001, LI-001, LI-002, TL-001, CB-001, TB-001, BQ-001,
EM-001, LK-001, FN-001 and IM-001, one run each, each compared with the way and the result 
[tests/test_writer.py](../../test_writer.py) `Record`
gives offline for that case and edit.

Measured: 18 measurements, each on one Doc, as the list asks. The file is [item-M5.json](item-M5.json).

**M5 PA-001 F01** (input from cases.py, PA-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F01 of PA-001 (change a word), then `md2gdoc sync`. Exit 0; the way: requests; 2
  requests in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - Alpha line one
  + CHANGED line one
  ```

  The export:

  ```text
  - Alpha line one beta line two
  + CHANGED line one beta line two
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 PA-001 F03** (input from cases.py, PA-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F03 of PA-001 (add a line after a paragraph line), then `md2gdoc sync`. Exit 0; the
  way: requests; 1 request in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 1 requests
  ```

  The edit made in the file:

  ```text
  + ADDEDLINE here
  ```

  The export:

  ```text
  - Alpha line one beta line two
  + Alpha line one ADDEDLINE here beta line two
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 HD-001 F01** (input from cases.py, HD-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F01 of HD-001 (change a word), then `md2gdoc sync`. Exit 0; the way: requests; 2
  requests in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - ## Alpha heading here
  + ## CHANGED heading here
  ```

  The export:

  ```text
  - ## **Alpha heading here**
  + ## **CHANGED heading here**
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 HD-001 F03** (input from cases.py, HD-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (a request no recorded case proves on the
  model of a Doc (updateParagraphStyle heading on a heading paragraph, text, between heading and para), until a live run
  measures it); run A matches it in the way, the file and the export.
- **write**: the record's file edit F03 of HD-001 (add a line after a heading line), then `md2gdoc sync`. Exit 0; the
  way: whole replace (a request no recorded case proves on the model of a Doc (updateParagraphStyle heading on a heading
  paragraph, text, between heading and para), until a live run measures it); the closing check: not run: no requests
  sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a request no recorded case proves on the model of a Doc (updateParagraphStyle heading on a
       heading paragraph, text, between heading and para), until a live run measures it
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a request no recorded case proves on the model of a Doc (updateParagraphStyle heading on a heading paragraph, text, between heading and para), until a live run measures it)
  ```

  The edit made in the file:

  ```text
  + ## ADDEDLINE heading
  ```

  The export:

  ```text
  + ## **ADDEDLINE heading**
  + 
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 LI-001 F01** (input from cases.py, LI-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F01 of LI-001 (change a word), then `md2gdoc sync`. Exit 0; the way: requests; 2
  requests in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - - Alpha item one
  + - CHANGED item one
  ```

  The export:

  ```text
  - - Alpha item one  
  + - CHANGED item one  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 LI-001 F03** (input from cases.py, LI-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F03 of LI-001 (add a line after a list item line), then `md2gdoc sync`. Exit 0; the
  way: requests; 1 request in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 1 requests
  ```

  The edit made in the file:

  ```text
  + - ADDEDLINE item
  ```

  The export:

  ```text
  + - ADDEDLINE item  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 LI-002 F01** (input from cases.py, LI-002; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F01 of LI-002 (change a word), then `md2gdoc sync`. Exit 0; the way: requests; 2
  requests in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - 1. Alpha item one
  + 1. CHANGED item one
  ```

  The export:

  ```text
  - 1. Alpha item one  
  + 1. CHANGED item one  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 LI-002 F03** (input from cases.py, LI-002; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W4 of PD-005: a new numbered item); run
  A matches it in the way, the file and the export.
- **write**: the record's file edit F03 of LI-002 (add a line after a list item line), then `md2gdoc sync`. Exit 0; the
  way: whole replace (hole W4 of PD-005: a new numbered item); the closing check: not run: no requests sent; the Doc
  reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W4 of PD-005: a new numbered item
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W4 of PD-005: a new numbered item)
  ```

  The edit made in the file:

  ```text
  + 2. ADDEDLINE item
  ```

  The export:

  ```text
  - 2. Beta item two  
  - 3. Gamma item three
  + 2. ADDEDLINE item  
  + 3. Beta item two  
  + 4. Gamma item three
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 TL-001 F01** (input from cases.py, TL-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F01 of TL-001 (change a word), then `md2gdoc sync`. Exit 0; the way: requests; 2
  requests in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - - [ ] Alpha task one
  + - [ ] CHANGED task one
  ```

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [ ] CHANGED task one  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 TL-001 F03** (input from cases.py, TL-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F03 of TL-001 (add a line after a task item line), then `md2gdoc sync`. Exit 0; the
  way: requests; 1 request in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 1 requests
  ```

  The edit made in the file:

  ```text
  + - [ ] ADDEDLINE task
  ```

  The export:

  ```text
  + - [ ] ADDEDLINE task  
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 CB-001 F01** (input from cases.py, CB-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F01 of CB-001 (change a word), then `md2gdoc sync`. Exit 0; the way: requests; 2
  requests in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - alpha = 1
  + CHANGED = 1
  ```

  The export:

  ```text
  - alpha = 1
  + CHANGED = 1
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 CB-001 F03** (input from cases.py, CB-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (a request no recorded case proves on the
  model of a Doc (deleteContentRange on a code paragraph, text, between edge and edge), until a live run measures it);
  run A matches it in the way, the file and the export.
- **write**: the record's file edit F03 of CB-001 (add a line after a code line), then `md2gdoc sync`. Exit 0; the way:
  whole replace (a request no recorded case proves on the model of a Doc (deleteContentRange on a code paragraph, text,
  between edge and edge), until a live run measures it); the closing check: not run: no requests sent; the Doc reads as
  the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: a request no recorded case proves on the model of a Doc (deleteContentRange on a code 
      paragraph, text, between edge and edge), until a live run measures it
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (a request no recorded case proves on the model of a Doc (deleteContentRange on a code paragraph, text, between edge and edge), until a live run measures it)
  ```

  The edit made in the file:

  ```text
  + ADDEDLINE = 9
  ```

  The export:

  ```text
  + ADDEDLINE = 9
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 TB-001 F01** (input from cases.py, TB-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F01 of TB-001 (change a word), then `md2gdoc sync`. Exit 0; the way: requests; 2
  requests in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - | alpha cell | one |
  + | CHANGED cell | one |
  ```

  The export:

  ```text
  - | alpha cell | one |
  + | CHANGED cell | one |
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 TB-001 F03** (input from cases.py, TB-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W5 of PD-005: a table or a row added);
  run A matches it in the way, the file and the export.
- **write**: the record's file edit F03 of TB-001 (add a line after a table cell line), then `md2gdoc sync`. Exit 0; the
  way: whole replace (hole W5 of PD-005: a table or a row added); the closing check: not run: no requests sent; the Doc
  reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W5 of PD-005: a table or a row added
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W5 of PD-005: a table or a row added)
  ```

  The edit made in the file:

  ```text
  + | ADDEDLINE | nine |
  ```

  The export:

  ```text
  + | ADDEDLINE | nine |
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 BQ-001 F01** (input from cases.py, BQ-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F01 of BQ-001 (change a word), then `md2gdoc sync`. Exit 0; the way: requests; 2
  requests in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - > Alpha quote one
  + > CHANGED quote one
  ```

  The export:

  ```text
  - > Alpha quote one beta quote two
  + > CHANGED quote one beta quote two
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 BQ-001 F03** (input from cases.py, BQ-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F03 of BQ-001 (add a line after a quote line), then `md2gdoc sync`. Exit 0; the way:
  requests; 1 request in 1 batch; the closing check: passed; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 1 requests
  ```

  The edit made in the file:

  ```text
  + > ADDEDLINE quote
  ```

  The export:

  ```text
  - > Alpha quote one beta quote two
  + > Alpha quote one ADDEDLINE quote beta quote two
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 EM-001 F01** (input from cases.py, EM-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W11 of PD-005: a style or a link taken
  off words); run A matches it in the way, the file and the export.
- **write**: the record's file edit F01 of EM-001 (change a word), then `md2gdoc sync`. Exit 0; the way: whole replace
  (hole W11 of PD-005: a style or a link taken off words); the closing check: not run: no requests sent; the Doc reads
  as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W11 of PD-005: a style or a link taken off words
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W11 of PD-005: a style or a link taken off words)
  ```

  The edit made in the file:

  ```text
  - A line with **alpha bold** and *beta italic* words.
  + A line with **CHANGED bold** and *beta italic* words.
  ```

  The export:

  ```text
  - A line with **alpha bold** and *beta italic* words.
  + A line with **CHANGED bold** and *beta italic* words.
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 EM-001 F03** (input from cases.py, EM-001; the edit the record's; one run):

- What PD-005 says the run does: the way and the Doc [tests/test_writer.py](../../test_writer.py) `Record` gives offline
 (`offline`).
- Offline, the model of a Doc syncs the first file edit by: whole replace (hole W11 of PD-005: a style or a link taken
  off words); run A matches it in the way, the file and the export.
- **write**: the record's file edit F03 of EM-001 (add a line after a emphasis line), then `md2gdoc sync`. Exit 0; the
  way: whole replace (hole W11 of PD-005: a style or a link taken off words); the closing check: not run: no requests
  sent; the Doc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  a whole replace of the Doc: hole W11 of PD-005: a style or a link taken off words
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by a whole replace (hole W11 of PD-005: a style or a link taken off words)
  ```

  The edit made in the file:

  ```text
  + ADDEDLINE *more*
  ```

  The export:

  ```text
  - A line with **alpha bold** and *beta italic* words.
  + A line with **alpha bold** and *beta italic* words. ADDEDLINE *more*
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**M5 LK-001 F01**: not measured: not begun: stage 2's limit of 130 Docs was reached, after Docs spent on third runs of
M6 and on runs Google's errors left unfinished.

**M5 LK-001 F03**: not measured: not begun: stage 2's limit of 130 Docs was reached, after Docs spent on third runs of
M6 and on runs Google's errors left unfinished.

**M5 FN-001 F01**: not measured: not begun: stage 2's limit of 130 Docs was reached, after Docs spent on third runs of
M6 and on runs Google's errors left unfinished.

**M5 FN-001 F03**: not measured: not begun: stage 2's limit of 130 Docs was reached, after Docs spent on third runs of
M6 and on runs Google's errors left unfinished.

## M1: the writer's request combinations never sent in one batch

Asked: The writer's request combinations the record and pilot never sent in one batch, (a) to (j), each on two cases, by
the requests md2gdoc's plan_b plans with the guard of SHAPES lifted; (e) by R6's pair and the delete of the tool's
`[x] `, which plan_b does not plan.

Measured: 20 measurements, each on two Docs; the two runs agree in all 20. The file is [item-M1.json](item-M1.json).

Gathered from the file:

- M1 (a) a new paragraph with a bold word, PA-001, run A: md2gdoc reads the export after the last step as the file the
  edit gives: yes.
- M1 (a) a new paragraph with a bold word, EM-001, run A: md2gdoc reads the export after the last step as the file the
  edit gives: yes.
- M1 (b) a new heading with an em word, PA-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- M1 (b) a new heading with an em word, EM-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- M1 (c) a new paragraph after the last item, LI-001, run A: md2gdoc reads the export after the last step as the file
  the edit gives: yes; the items before: `Alpha item one` LIST_1 level 0, `Beta item two` LIST_1 level 0,
  `Gamma item three` LIST_1 level 0; after `write`: `Alpha item one` LIST_1 level 0, `Beta item two` LIST_1 level 0,
  `Gamma item three` LIST_1 level 0.
- M1 (c) a new paragraph after the last item, TL-001, run A: md2gdoc reads the export after the last step as the file
  the edit gives: yes; the items before: `Alpha task one` LIST_1 level 0, `Beta task two` LIST_1 level 0,
  `Gamma task three` LIST_1 level 0; after `write`: `Alpha task one` LIST_1 level 0, `Beta task two` LIST_1 level 0,
  `Gamma task three` LIST_1 level 0.
- M1 (d) a new bullet list, no list beside, PA-001, run A: md2gdoc reads the export after the last step as the file the
  edit gives: yes.
- M1 (d) a new box list, no list beside, PA-001, run A: md2gdoc reads the export after the last step as the file the
  edit gives: yes.
- M1 (e) TL-001, the tool's `[x] ` on Gamma, run A: the items before: `Alpha task one` LIST_1 level 0, `Beta task two`
  LIST_1 level 0, `Gamma task three` LIST_1 level 0; after `literal`: `Alpha task one` LIST_1 level 0, `Beta task two`
  LIST_1 level 0, `[x] Gamma task three` LIST_1 level 0; after `untick both`: `Alpha task one` LIST_1 level 0,
  `Beta task two` LIST_2 level 0, `Gamma task three` LIST_1 level 0.
- M1 (e) TL-001, the tool's `[x] ` on Beta, run A: the items before: `Alpha task one` LIST_1 level 0, `Beta task two`
  LIST_1 level 0, `Gamma task three` LIST_1 level 0; after `literal`: `Alpha task one` LIST_1 level 0,
  `[x] Beta task two` LIST_1 level 0, `Gamma task three` LIST_1 level 0; after `untick both`: `Alpha task one` LIST_1
  level 0, `Beta task two` LIST_2 level 0, `Gamma task three` LIST_1 level 0.
- M1 (f) a word changed and the paragraph made an item, PA-001, run A: md2gdoc reads the export after the last step as
  the file the edit gives: yes.
- M1 (f) the first paragraph's word changed and made an item, PA-001, run A: md2gdoc reads the export after the last
  step as the file the edit gives: yes.
- M1 (g) a word changed and the paragraph made a heading, PA-001, run A: md2gdoc reads the export after the last step as
  the file the edit gives: yes.
- M1 (g) the first paragraph's word changed and made a heading, PA-001, run A: md2gdoc reads the export after the last
  step as the file the edit gives: yes.
- M1 (h) two code lines deleted with the break before, CB-001, run A: md2gdoc reads the export after the last step as
  the file the edit gives: yes.
- M1 (h) a code line added after the last and an earlier one changed, CB-001, run A: md2gdoc reads the export after the
  last step as the file the edit gives: yes.
- M1 (i) an item moved to the end, LI-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes; the items before: `Alpha item one` LIST_1 level 0, `Beta item two` LIST_1 level 0, `Gamma item three`
  LIST_1 level 0; after `write`: `Beta item two` LIST_1 level 0, `Gamma item three` LIST_1 level 0, `Alpha item one`
  LIST_1 level 0.
- M1 (i) the ticked item moved to the end, which plan_b writes as the open item after it moved up, TL-001, run A:
  md2gdoc reads the export after the last step as the file the edit gives: yes; the items before: `Alpha task one`
  LIST_1 level 0, `Beta task two` LIST_1 level 0, `Gamma task three` LIST_1 level 0; after `write`: `Alpha task one`
  LIST_1 level 0, `Gamma task three` LIST_1 level 0, `Beta task two` LIST_1 level 0.
- M1 (j) two cells of a row changed, TB-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- M1 (j) two cells of the last row changed, TB-001, run A: md2gdoc reads the export after the last step as the file the
  edit gives: yes.

**M1 (a) a new paragraph with a bold word, PA-001** (input from cases.py, PA-001; the two runs agree byte for byte):

- **write**: the file's `Para before the block.` made `Para before the block. Delta **bold** words.`: the requests
  md2gdoc's plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + Delta **bold** words.
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + "Delta "{bold}"bold"" words.\n"
  ```


**M1 (a) a new paragraph with a bold word, EM-001** (input from cases.py, EM-001; the two runs agree byte for byte):

- **write**: the file's `Para before the block.` made `Para before the block. Delta **bold** words.`: the requests
  md2gdoc's plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + Delta **bold** words.
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + "Delta "{bold}"bold"" words.\n"
  ```


**M1 (b) a new heading with an em word, PA-001** (input from cases.py, PA-001; the two runs agree byte for byte):

- **write**: the file's `Para before the block.` made `Para before the block. ## Delta *em* heading`: the requests
  md2gdoc's plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + ## **Delta *em* heading**
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + HEADING_2 "Delta "{italic}"em"" heading\n"
  ```


**M1 (b) a new heading with an em word, EM-001** (input from cases.py, EM-001; the two runs agree byte for byte):

- **write**: the file's `Para before the block.` made `Para before the block. ## Delta *em* heading`: the requests
  md2gdoc's plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + ## **Delta *em* heading**
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + HEADING_2 "Delta "{italic}"em"" heading\n"
  ```


**M1 (c) a new paragraph after the last item, LI-001** (input from cases.py, LI-001; the two runs agree byte for byte):

- **write**: the file's `- Gamma item three` made `- Gamma item three Delta para words.`: the requests md2gdoc's plan_b
  plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + Delta para words.
  + 
  ```

  The Doc's paragraphs:

  ```text
  + "Delta para words.\n"
  ```


**M1 (c) a new paragraph after the last item, TL-001** (input from cases.py, TL-001; the two runs agree byte for byte):

- **write**: the file's `- [ ] Gamma task three` made `- [ ] Gamma task three Delta para words.`: the requests md2gdoc's
  plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + Delta para words.
  + 
  ```

  The Doc's paragraphs:

  ```text
  + "Delta para words.\n"
  ```


**M1 (d) a new bullet list, no list beside, PA-001** (input from cases.py, PA-001; the two runs agree byte for byte):

- **write**: the file's `Para before the block.` made `Para before the block. * Delta item`: the requests md2gdoc's
  plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + * Delta item
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + bullet(●, {"underline": false}) "Delta item\n"
  ```


**M1 (d) a new box list, no list beside, PA-001** (input from cases.py, PA-001; the two runs agree byte for byte):

- **write**: the file's `Para before the block.` made `Para before the block. - [ ] Delta box`: the requests md2gdoc's
  plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + - [ ] Delta box
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Delta box\n"
  ```


**M1 (e) TL-001, the tool's `[x] ` on Gamma** (input from cases.py, TL-001; the two runs agree byte for byte):

- **literal**: the tool's literal tick: `insertText` of `[x] ` at the start of `Gamma task three`, as the writer writes
  a tick. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [ ] Gamma task three
  + - [ ] \[x\] Gamma task three
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Gamma task three\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "[x] Gamma task three\n"
  ```

- **untick both**: one batch: the `[x] ` before `Gamma task three` deleted, then R6's untick pair over `Beta task two`,
  `deleteParagraphBullets` then `createParagraphBullets` BULLET_CHECKBOX, its newline left out. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Beta task two  
  - - [ ] \[x\] Gamma task three
  + - [ ] Beta task two  
  + - [ ] Gamma task three
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  - bullet(GLYPH_TYPE_UNSPECIFIED) "[x] Gamma task three\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "Gamma task three\n"
  ```


**M1 (e) TL-001, the tool's `[x] ` on Beta** (input from cases.py, TL-001; the two runs agree byte for byte):

- **literal**: the tool's literal tick: `insertText` of `[x] ` at the start of `Beta task two`, as the writer writes a
  tick. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Beta task two  
  + - [x] \[x\] Beta task two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "[x] Beta task two\n"
  ```

- **untick both**: one batch: the `[x] ` before `Beta task two` deleted, then R6's untick pair over `Beta task two`,
  `deleteParagraphBullets` then `createParagraphBullets` BULLET_CHECKBOX, its newline left out. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] \[x\] Beta task two  
  + - [ ] Beta task two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "[x] Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  ```


**M1 (f) a word changed and the paragraph made an item, PA-001** (input from cases.py, PA-001; the two runs agree byte
for byte):

- **write**: the file's `Alpha line one beta line two` made `* Alpha line uno beta line two`: the requests md2gdoc's
  plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Alpha line one beta line two
  + * Alpha line uno beta line two
  ```

  The Doc's paragraphs:

  ```text
  - "Alpha line one beta line two\n"
  + bullet(●, {"underline": false}) "Alpha line uno beta line two\n"
  ```


**M1 (f) the first paragraph's word changed and made an item, PA-001** (input from cases.py, PA-001; the two runs agree
byte for byte):

- **write**: the file's `Para before the block.` made `* Para before the blok.`: the requests md2gdoc's plan_b plans for
  it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  + * Para before the blok.
  ```

  The Doc's paragraphs:

  ```text
  - "Para before the block.\n"
  + bullet(●, {"underline": false}) "Para before the blok.\n"
  ```


**M1 (g) a word changed and the paragraph made a heading, PA-001** (input from cases.py, PA-001; the two runs agree byte
for byte):

- **write**: the file's `Alpha line one beta line two` made `## Alpha line uno beta line two`: the requests md2gdoc's
  plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Alpha line one beta line two
  + ## **Alpha line uno beta line two**
  ```

  The Doc's paragraphs:

  ```text
  - "Alpha line one beta line two\n"
  + HEADING_2 "Alpha line uno beta line two\n"
  ```


**M1 (g) the first paragraph's word changed and made a heading, PA-001** (input from cases.py, PA-001; the two runs
agree byte for byte):

- **write**: the file's `Para before the block.` made `## Para before the blok.`: the requests md2gdoc's plan_b plans
  for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  + ## **Para before the blok.**
  ```

  The Doc's paragraphs:

  ```text
  - "Para before the block.\n"
  + HEADING_2 "Para before the blok.\n"
  ```


**M1 (h) two code lines deleted with the break before, CB-001** (input from cases.py, CB-001; the two runs agree byte
for byte):

- **write**: the file's `beta = 2 gamma = 3` made ``: the requests md2gdoc's plan_b plans for it on the Doc as read, one
  batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - beta = 2
  - gamma = 3
  ```

  The Doc's paragraphs:

  ```text
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  ```


**M1 (h) a code line added after the last and an earlier one changed, CB-001** (input from cases.py, CB-001; the two
runs agree byte for byte):

- **write**: the file's `alpha = 1 beta = 2 gamma = 3` made `alpha = 9 beta = 2 gamma = 3 delta = 4`: the requests
  md2gdoc's plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - alpha = 1
  + alpha = 9
  + delta = 4
  ```

  The Doc's paragraphs:

  ```text
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  + {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"9\n"
  + {fontSize,foregroundColor,Roboto Mono}"delta = 4\n"
  ```


**M1 (i) an item moved to the end, LI-001** (input from cases.py, LI-001; the two runs agree byte for byte):

- **write**: the file's `- Alpha item one - Beta item two - Gamma item three` made `- Beta item two - Gamma item three
  - Alpha item one`: the requests md2gdoc's plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Alpha item one  
  - - Gamma item three
  + - Gamma item three  
  + - Alpha item one
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  + bullet(-) "Alpha item one\n"
  ```


**M1 (i) the ticked item moved to the end, which plan_b writes as the open item after it moved up, TL-001** (input from
cases.py, TL-001; the two runs agree byte for byte):

- **write**: the file's `- [x] Beta task two - [ ] Gamma task three` made `- [ ] Gamma task three - [x] Beta task two`:
  the requests md2gdoc's plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Beta task two  
  - - [ ] Gamma task three
  + - [ ] Gamma task three  
  + - [x] Beta task two
  ```

  The Doc's paragraphs:

  ```text
  + bullet(GLYPH_TYPE_UNSPECIFIED) "Gamma task three\n"
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Gamma task three\n"
  ```


**M1 (j) two cells of a row changed, TB-001** (input from cases.py, TB-001; the two runs agree byte for byte):

- **write**: the file's `| alpha cell | one |` made `| delta cell | uno |`: the requests md2gdoc's plan_b plans for it
  on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | alpha cell | one |
  + | delta cell | uno |
  ```

  The Doc's paragraphs:

  ```text
  - cell 1,0: "alpha cell\n"
  - cell 1,1: "one\n"
  + cell 1,0: "delta cell\n"
  + cell 1,1: "uno\n"
  ```


**M1 (j) two cells of the last row changed, TB-001** (input from cases.py, TB-001; the two runs agree byte for byte):

- **write**: the file's `| gamma cell | three |` made `| gamma cellz | threez |`: the requests md2gdoc's plan_b plans
  for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | gamma cell | three |
  + | gamma cellz | threez |
  ```

  The Doc's paragraphs:

  ```text
  - cell 2,0: "gamma cell\n"
  - cell 2,1: "three\n"
  + cell 2,0: "gamma cellz\n"
  + cell 2,1: "threez\n"
  ```


## M3: the model's text style rules

Asked: A style set in a heading (bold dropped, set again), a style beside a link, an insert at a paragraph's very start
before styled words, an insert right after a link, the named style set over styled words.

Measured: 5 measurements, each on two Docs; the two runs agree in all 5. The file is [item-M3.json](item-M3.json).

**M3 a heading's bold taken off and put back, HD-005** (input from cases.py, HD-005; the two runs agree byte for byte):

- **bold off**: `updateTextStyle` `bold` false over the heading's words `Alpha heading here`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - ## **Alpha heading here**
  + ## Alpha heading here
  ```

  The Doc's paragraphs:

  ```text
  - HEADING_2 {bold}"Alpha heading here""\n"
  + HEADING_2 "Alpha heading here\n"
  ```

- **bold on**: `updateTextStyle` `bold` true over the same words. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - ## Alpha heading here
  + ## **Alpha heading here**
  ```


**M3 a style one space after a link, LK-001** (input from cases.py, LK-001; the two runs agree byte for byte):

- **bold**: `updateTextStyle` `bold` over `in`, one space after the link `alpha link`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with [alpha link](https://example.com/page-one) in it.
  + A line with [alpha link](https://example.com/page-one) **in** it.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{foregroundColor,link,underline}"alpha link"" in it.\n"
  + "A line with "{foregroundColor,link,underline}"alpha link"" "{bold}"in"" it.\n"
  ```


**M3 an insert at a paragraph's start before bold words and before a link** (input from live.py: a paragraph opening
with bold words and one opening with a link; the two runs agree byte for byte):

- **insert**: `insertText` of `Delta ` at the very start of `Alpha bold words one.` and of `Alpha link words two.`, one
  batch, the last place first. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - **Alpha bold** words one.
  + **Delta Alpha bold** words one.
  - [Alpha link](https://example.com/page-one) words two.
  + Delta [Alpha link](https://example.com/page-one) words two.
  ```

  The Doc's paragraphs:

  ```text
  - {bold}"Alpha bold"" words one.\n"
  + {bold}"Delta Alpha bold"" words one.\n"
  - {foregroundColor,link,underline}"Alpha link"" words two.\n"
  + "Delta "{foregroundColor,link,underline}"Alpha link"" words two.\n"
  ```


**M3 an insert right after a link, LK-001** (input from cases.py, LK-001; the two runs agree byte for byte):

- **insert**: `insertText` of `s delta` at the index right after the link's last character, inside its paragraph.
  Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with [alpha link](https://example.com/page-one) in it.
  + A line with [alpha link](https://example.com/page-one)s delta in it.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{foregroundColor,link,underline}"alpha link"" in it.\n"
  + "A line with "{foregroundColor,link,underline}"alpha link""s delta"" in it.\n"
  ```


**M3 the named style set over styled words** (input from live.py: a paragraph holding bold, italic, a code span and a
link; the two runs agree byte for byte):

- **heading**: `updateParagraphStyle` HEADING_2 over the paragraph `A line with ...`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with **alpha bold**, *beta italic*, `gamma code` and [delta link](https://example.com/page-one) words.
  + ## **A line with alpha bold, *beta italic*, `gamma code` and [delta link](https://example.com/page-one) words.**
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{bold}"alpha bold"", "{italic}"beta italic"", "{foregroundColor,Roboto Mono}"gamma code"" and 
      "{foregroundColor,link,underline}"delta link"" words.\n"
  + HEADING_2 "A line with "{bold}"alpha bold"", "{italic}"beta italic"", "{foregroundColor,Roboto Mono}"gamma code"" 
      and "{foregroundColor,link,underline}"delta link"" words.\n"
  ```

- **normal**: `updateParagraphStyle` NORMAL_TEXT over it again. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - ## **A line with alpha bold, *beta italic*, `gamma code` and [delta link](https://example.com/page-one) words.**
  + A line with alpha bold, *beta italic*, `gamma code` and [delta link](https://example.com/page-one) words.
  ```

  The Doc's paragraphs:

  ```text
  - HEADING_2 "A line with "{bold}"alpha bold"", "{italic}"beta italic"", "{foregroundColor,Roboto Mono}"gamma code"" 
      and "{foregroundColor,link,underline}"delta link"" words.\n"
  + "A line with alpha bold, "{italic}"beta italic"", "{foregroundColor,Roboto Mono}"gamma code"" and 
      "{foregroundColor,link,underline}"delta link"" words.\n"
  ```


## C4: a heading made, a new box list and two new paragraphs beside a block or the body's end

Asked: A paragraph made a heading and a heading's level beside a code block or the body's end (HD-001, CB-001); a new
box list after a paragraph with an empty paragraph or a code block after it (PA-001, CB-001); two new paragraphs in one
insert (PA-001).

Measured: 5 measurements, each on two Docs; the two runs agree in all 5. The file is [item-C4.json](item-C4.json).

Gathered from the file:

- C4 a new box list after a paragraph with an empty paragraph after it, PA-001, run A: md2gdoc reads the export after
  the last step as the file the edit gives: yes.
- C4 a new box list after a paragraph with an empty paragraph and a code block after it, CB-001, run A: md2gdoc reads
  the export after the last step as the file the edit gives: yes.
- C4 two new paragraphs in one insert, PA-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- C4 `Para after the block.` made `##`, then `###`, HD-001, run A: md2gdoc reads the export after the last step as the
  file the edit gives: yes.
- C4 `Para after the block.` made `##`, then `###`, CB-001, run A: md2gdoc reads the export after the last step as the
  file the edit gives: yes.

**C4 a new box list after a paragraph with an empty paragraph after it, PA-001** (input from cases.py, PA-001; the two
runs agree byte for byte):

- **write**: the file's `Para before the block.` made `Para before the block. - [ ] Delta box`: the requests md2gdoc's
  plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + - [ ] Delta box
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Delta box\n"
  ```


**C4 a new box list after a paragraph with an empty paragraph and a code block after it, CB-001** (input from cases.py,
CB-001; the two runs agree byte for byte):

- **write**: the file's `Para before the block.` made `Para before the block. - [ ] Delta box`: the requests md2gdoc's
  plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + - [ ] Delta box
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Delta box\n"
  ```


**C4 two new paragraphs in one insert, PA-001** (input from cases.py, PA-001; the two runs agree byte for byte):

- **write**: the file's `Para before the block.` made `Para before the block. Delta one. Delta two.`: the requests
  md2gdoc's plan_b plans for it on the Doc as read, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + Delta one.
  + 
  + Delta two.
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + "Delta one.\n"
  + "\n"
  + "Delta two.\n"
  ```


**C4 `Para after the block.` made `##`, then `###`, HD-001** (input from cases.py, HD-001; the two runs agree byte for
byte):

- **##**: `Para after the block.`, after a heading, at the body's end, made `## ` in the file: the requests md2gdoc's
  plan_b plans. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para after the block.
  + ## **Para after the block.**
  ```

  The Doc's paragraphs:

  ```text
  - "Para after the block.\n"
  + HEADING_2 "Para after the block.\n"
  ```

- **###**: `##` made `###` in the file: the requests md2gdoc's plan_b plans on the Doc as read. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - ## **Para after the block.**
  + ### **Para after the block.**
  ```

  The Doc's paragraphs:

  ```text
  - HEADING_2 "Para after the block.\n"
  + HEADING_3 "Para after the block.\n"
  ```


**C4 `Para after the block.` made `##`, then `###`, CB-001** (input from cases.py, CB-001; the two runs agree byte for
byte):

- **##**: `Para after the block.`, after a code block, made `## ` in the file: the requests md2gdoc's plan_b plans.
  Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para after the block.
  + ## **Para after the block.**
  ```

  The Doc's paragraphs:

  ```text
  - "Para after the block.\n"
  + HEADING_2 "Para after the block.\n"
  ```

- **###**: `##` made `###` in the file: the requests md2gdoc's plan_b plans on the Doc as read. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - ## **Para after the block.**
  + ### **Para after the block.**
  ```

  The Doc's paragraphs:

  ```text
  - HEADING_2 "Para after the block.\n"
  + HEADING_3 "Para after the block.\n"
  ```


## M2: a word changed where the model's export differs from Google's

Asked: A word changed in BQ-002, BQ-004, BQ-005, CB-372, CB-351 and in LI-003 after its D35 (the bullet taken off the
first item), by the requests the writer sends for a word.

Measured: 6 measurements, each on two Docs; the two runs agree in all 6. The file is [item-M2.json](item-M2.json).

Gathered from the file:

- M2 BQ-002 a word changed, run A: md2gdoc reads the export after the last step as the file the edit gives: yes;
  md2gdoc's plan_b on the Doc read before plans the whole replace, hole W2 of PD-005: a quote's depth changed.
- M2 BQ-004 a word changed, run A: md2gdoc reads the export after the last step as the file the edit gives: yes;
  md2gdoc's plan_b on the Doc read before plans 2 requests.
- M2 BQ-005 a word changed, run A: md2gdoc reads the export after the last step as the file the edit gives: yes;
  md2gdoc's plan_b on the Doc read before plans 2 requests.
- M2 CB-372 a word changed, run A: md2gdoc reads the export after the last step as the file the edit gives: no;
  md2gdoc's plan_b on the Doc read before plans 2 requests.
- M2 CB-351 a word changed, run A: md2gdoc reads the export after the last step as the file the edit gives: yes;
  md2gdoc's plan_b on the Doc read before plans 2 requests.

**M2 BQ-002 a word changed** (input from cases.py, BQ-002; the two runs agree byte for byte):

- **word**: `inner` of `Beta inner quote` made `inside` by the requests the writer sends for a word
  (`deleteContentRange`, `insertText`), one batch. Applied.
  The model gives the same Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  - > > Beta inner quote
  + > > Beta inside quote
  ```

  The Doc's paragraphs:

  ```text
  - "Beta inner quote\n"
  + "Beta inside quote\n"
  ```


**M2 BQ-004 a word changed** (input from cases.py, BQ-004; the two runs agree byte for byte):

- **word**: `two` of `Beta item two` made `deux` by the requests the writer sends for a word (`deleteContentRange`,
  `insertText`), one batch. Applied.
  The model gives the same Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  - > - Beta item two  
  + > - Beta item deux  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Beta item two\n"
  + bullet(-) "Beta item deux\n"
  ```


**M2 BQ-005 a word changed** (input from cases.py, BQ-005; the two runs agree byte for byte):

- **word**: `two` of `Beta paragraph two` made `deux` by the requests the writer sends for a word (`deleteContentRange`,
  `insertText`), one batch. Applied.
  The model gives the same Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  - > Beta paragraph two
  + > Beta paragraph deux
  ```

  The Doc's paragraphs:

  ```text
  - "Beta paragraph two\n"
  + "Beta paragraph deux\n"
  ```


**M2 CB-372 a word changed** (input from cases.py, CB-372; the two runs agree byte for byte):

- **word**: `2` of `beta = 2` made `5` by the requests the writer sends for a word (`deleteContentRange`, `insertText`),
  one batch. Applied.
  The model gives the same Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  - beta = 2
  + beta = 5
  ```

  The Doc's paragraphs:

  ```text
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  + {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"5\n"
  ```


**M2 CB-351 a word changed** (input from cases.py, CB-351; the two runs agree byte for byte):

- **word**: `heading` of `A heading` made `headline` by the requests the writer sends for a word (`deleteContentRange`,
  `insertText`), one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - ## **A heading**
  + ## **A headline**
  ```

  The Doc's paragraphs:

  ```text
  - HEADING_2 {foregroundColor}"\ue907""A heading\n"
  + HEADING_2 {foregroundColor}"\ue907""A headline\n"
  ```


**M2 LI-003 the bullet taken off the first item, then a word changed in the next** (input from cases.py, LI-003; the two
runs agree byte for byte):

- **no bullet**: `deleteParagraphBullets` over `Alpha item one`, as the record's LI-003 D35. Applied.
  The model gives the same Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  - - Alpha item one  
  -   - Beta item two  
  -     - Gamma item three  
  + Alpha item one
  + 
  + - Beta item two  
  +   - Gamma item three  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  + "Alpha item one\n"
  ```

- **word**: `two` of `Beta item two` made `deux` (`deleteContentRange`, `insertText`), one batch. Applied.
  The model gives the same Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  - - Beta item two  
  + - Beta item deux  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Beta item two\n"
  + bullet(-) "Beta item deux\n"
  ```


## W11: styles taken off

Asked: updateTextStyle with bold, italic and strikethrough false, the font cleared, the link cleared; each on words not
just inserted and on words inserted in the run (EM-001 raw D01's shape).

Measured: 10 measurements, each on two Docs; the two runs agree in all 10. The file is [item-W11.json](item-W11.json).

**W11 bold taken off words not just inserted, EM-001** (input from cases.py, EM-001; the two runs agree byte for byte):

- **off**: `updateTextStyle` `bold` false over `alpha bold`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with **alpha bold** and *beta italic* words.
  + A line with alpha bold and *beta italic* words.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{bold}"alpha bold"" and "{italic}"beta italic"" words.\n"
  + "A line with ""alpha bold"" and "{italic}"beta italic"" words.\n"
  ```


**W11 bold taken off words inserted in the run, EM-001** (input from cases.py, EM-001; the two runs agree byte for
byte):

- **off**: one batch: `alpha` of `alpha bold` deleted, `delta` put in at its index, then `updateTextStyle` `bold` false
  over `delta` (EM-001 raw D01's shape). Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with **alpha bold** and *beta italic* words.
  + A line with delta **bold** and *beta italic* words.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{bold}"alpha bold"" and "{italic}"beta italic"" words.\n"
  + "A line with ""delta"{bold}" bold"" and "{italic}"beta italic"" words.\n"
  ```


**W11 italic taken off words not just inserted, EM-001** (input from cases.py, EM-001; the two runs agree byte for
byte):

- **off**: `updateTextStyle` `italic` false over `beta italic`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with **alpha bold** and *beta italic* words.
  + A line with **alpha bold** and beta italic words.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{bold}"alpha bold"" and "{italic}"beta italic"" words.\n"
  + "A line with "{bold}"alpha bold"" and ""beta italic"" words.\n"
  ```


**W11 italic taken off words inserted in the run, EM-001** (input from cases.py, EM-001; the two runs agree byte for
byte):

- **off**: one batch: `beta` of `beta italic` deleted, `zeta` put in at its index, then `updateTextStyle` `italic` false
  over `zeta` (EM-001 raw D01's shape). Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with **alpha bold** and *beta italic* words.
  + A line with **alpha bold** and zeta *italic* words.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{bold}"alpha bold"" and "{italic}"beta italic"" words.\n"
  + "A line with "{bold}"alpha bold"" and ""zeta"{italic}" italic"" words.\n"
  ```


**W11 strikethrough taken off words not just inserted, ST-001** (input from cases.py, ST-001; the two runs agree byte
for byte):

- **off**: `updateTextStyle` `strikethrough` false over `alpha struck`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with ~~alpha struck~~ words.
  + A line with alpha struck words.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{strikethrough}"alpha struck"" words.\n"
  + "A line with ""alpha struck"" words.\n"
  ```


**W11 strikethrough taken off words inserted in the run, ST-001** (input from cases.py, ST-001; the two runs agree byte
for byte):

- **off**: one batch: `alpha` of `alpha struck` deleted, `delta` put in at its index, then `updateTextStyle`
  `strikethrough` false over `delta` (EM-001 raw D01's shape). Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with ~~alpha struck~~ words.
  + A line with delta ~~struck~~ words.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{strikethrough}"alpha struck"" words.\n"
  + "A line with ""delta"{strikethrough}" struck"" words.\n"
  ```


**W11 weightedFontFamily taken off words not just inserted, CS-001** (input from cases.py, CS-001; the two runs agree
byte for byte):

- **off**: `updateTextStyle` `fields` `weightedFontFamily` with an empty text style over `alpha code`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with `alpha code` in it.
  + A line with alpha code in it.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{foregroundColor,Roboto Mono}"alpha code"" in it.\n"
  + "A line with "{foregroundColor}"alpha code"" in it.\n"
  ```


**W11 weightedFontFamily taken off words inserted in the run, CS-001** (input from cases.py, CS-001; the two runs agree
byte for byte):

- **off**: one batch: `alpha` of `alpha code` deleted, `delta` put in at its index, then `updateTextStyle` `fields`
  `weightedFontFamily` with an empty text style over `delta` (EM-001 raw D01's shape). Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with `alpha code` in it.
  + A line with delta `code` in it.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{foregroundColor,Roboto Mono}"alpha code"" in it.\n"
  + "A line with "{foregroundColor}"delta"{foregroundColor,Roboto Mono}" code"" in it.\n"
  ```


**W11 link taken off words not just inserted, LK-001** (input from cases.py, LK-001; the two runs agree byte for byte):

- **off**: `updateTextStyle` `fields` `link` with an empty text style over `alpha link`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with [alpha link](https://example.com/page-one) in it.
  + A line with alpha link in it.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{foregroundColor,link,underline}"alpha link"" in it.\n"
  + "A line with ""alpha link"" in it.\n"
  ```


**W11 link taken off words inserted in the run, LK-001** (input from cases.py, LK-001; the two runs agree byte for
byte):

- **off**: one batch: `alpha` of `alpha link` deleted, `delta` put in at its index, then `updateTextStyle` `fields`
  `link` with an empty text style over `delta` (EM-001 raw D01's shape). Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with [alpha link](https://example.com/page-one) in it.
  + A line with delta [link](https://example.com/page-one) in it.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with "{foregroundColor,link,underline}"alpha link"" in it.\n"
  + "A line with delta"{foregroundColor,link,underline}" link"" in it.\n"
  ```


## W3: nesting, a new item at another depth, a nested untick, a bullet made a box

Asked: An item nested by one level; brought out; a new item at another depth than the item before; an untick of a nested
ticked item; one item of a bullet list made a box. Each by two candidates: the pair (deleteParagraphBullets then
createParagraphBullets), and leading tabs with createParagraphBullets.

Measured: 10 measurements, each on two Docs; the two runs agree in all 10. The file is [item-W3.json](item-W3.json).

Gathered from the file:

- W3 `Delta item four` nested by one level, the pair, run A: the items before: `Alpha item one` LIST_1 level 0,
  `Beta item two` LIST_1 level 1, `Gamma item three` LIST_1 level 2, `Delta item four` LIST_1 level 0; after `nest`:
  `Alpha item one` LIST_1 level 0, `Beta item two` LIST_1 level 1, `Gamma item three` LIST_1 level 2, `Delta item four`
  LIST_2 level 0.
- W3 `Delta item four` nested by one level, leading tabs, run A: the items before: `Alpha item one` LIST_1 level 0,
  `Beta item two` LIST_1 level 1, `Gamma item three` LIST_1 level 2, `Delta item four` LIST_1 level 0; after `nest`:
  `Alpha item one` LIST_1 level 0, `Beta item two` LIST_1 level 1, `Gamma item three` LIST_1 level 2, ` Delta item four`
  LIST_1 level 0.
- W3 `Beta item two` brought out to the first level, the pair, run A: the items before: `Alpha item one` LIST_1 level 0,
  `Beta item two` LIST_1 level 1, `Gamma item three` LIST_1 level 2, `Delta item four` LIST_1 level 0; after `out`:
  `Alpha item one` LIST_1 level 0, `Beta item two` LIST_2 level 0, `Gamma item three` LIST_1 level 2, `Delta item four`
  LIST_1 level 0.
- W3 `Beta item two` brought out to the first level, leading tabs, run A: the items before: `Alpha item one` LIST_1
  level 0, `Beta item two` LIST_1 level 1, `Gamma item three` LIST_1 level 2, `Delta item four` LIST_1 level 0; after
  `out`: `Alpha item one` LIST_1 level 0, `Beta item two` LIST_1 level 1, `Gamma item three` LIST_1 level 2,
  `Delta item four` LIST_1 level 0.
- W3 a new item one level deeper than the item before it, the pair, run A: the items before: `Alpha item one` LIST_1
  level 0, `Beta item two` LIST_1 level 0, `Gamma item three` LIST_1 level 0; after `new`: `Alpha item one` LIST_1 level
  0, `Beta item two` LIST_1 level 0, `Delta item new` LIST_2 level 0, `Gamma item three` LIST_1 level 0.
- W3 a new item one level deeper than the item before it, leading tabs, run A: the items before: `Alpha item one` LIST_1
  level 0, `Beta item two` LIST_1 level 0, `Gamma item three` LIST_1 level 0; after `new`: `Alpha item one` LIST_1 level
  0, `Beta item two` LIST_1 level 0, ` Delta item new` LIST_1 level 0, `Gamma item three` LIST_1 level 0.
- W3 a nested ticked item unticked, the pair, run A: the items before: `Alpha task one` LIST_1 level 0, `Beta task two`
  LIST_1 level 1, `Gamma task three` LIST_1 level 0; after `untick`: `Alpha task one` LIST_1 level 0, `Beta task two`
  LIST_2 level 0, `Gamma task three` LIST_1 level 0.
- W3 a nested ticked item unticked, leading tabs, run A: the items before: `Alpha task one` LIST_1 level 0,
  `Beta task two` LIST_1 level 1, `Gamma task three` LIST_1 level 0; after `untick`: `Alpha task one` LIST_1 level 0,
  `Beta task two` LIST_2 level 0, `Gamma task three` LIST_1 level 0.
- W3 `Beta item two` of a bullet list made a box, the pair, run A: the items before: `Alpha item one` LIST_1 level 0,
  `Beta item two` LIST_1 level 0, `Gamma item three` LIST_1 level 0; after `box`: `Alpha item one` LIST_1 level 0,
  `Beta item two` LIST_2 level 0, `Gamma item three` LIST_1 level 0.
- W3 `Beta item two` of a bullet list made a box, leading tabs, run A: the items before: `Alpha item one` LIST_1 level
  0, `Beta item two` LIST_1 level 0, `Gamma item three` LIST_1 level 0; after `box`: `Alpha item one` LIST_1 level 0,
  `Beta item two` LIST_1 level 0, `Gamma item three` LIST_1 level 0.

**W3 `Delta item four` nested by one level, the pair** (input from cases.py, LI-003; the two runs agree byte for byte):

- **nest**: `deleteParagraphBullets` over the item, a tab put at its start, then `createParagraphBullets`
  BULLET_DISC_CIRCLE_SQUARE over it and the tab, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Delta item four
  + * Delta item four
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Delta item four\n"
  + bullet(●, {"underline": false}) "Delta item four\n"
  ```


**W3 `Delta item four` nested by one level, leading tabs** (input from cases.py, LI-003; the two runs agree byte for
byte):

- **nest**: a tab put at the item's start, then `createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE over it and the tab,
  no `deleteParagraphBullets`, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Alpha item one  
  -   - Beta item two  
  -     - Gamma item three  
  - - Delta item four
  + * Alpha item one  
  +   * Beta item two  
  +     * Gamma item three  
  + * 	Delta item four
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  - bullet(-) "Beta item two\n"
  - bullet(-) "Gamma item three\n"
  - bullet(-) "Delta item four\n"
  + bullet(●) "Alpha item one\n"
  + bullet(○) "Beta item two\n"
  + bullet(■) "Gamma item three\n"
  + bullet(●) "\tDelta item four\n"
  ```


**W3 `Beta item two` brought out to the first level, the pair** (input from cases.py, LI-003; the two runs agree byte
for byte):

- **out**: `deleteParagraphBullets`, then `createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE, over the item, one batch.
  Applied.
  The model gives the same Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  -   - Beta item two  
  -     - Gamma item three  
  + * Beta item two  
  +   - Gamma item three  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Beta item two\n"
  + bullet(●, {"underline": false}) "Beta item two\n"
  ```


**W3 `Beta item two` brought out to the first level, leading tabs** (input from cases.py, LI-003; the two runs agree
byte for byte):

- **out**: `createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE over the item alone, no `deleteParagraphBullets`, one
  batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Alpha item one  
  -   - Beta item two  
  -     - Gamma item three  
  - - Delta item four
  + * Alpha item one  
  +   * Beta item two  
  +     * Gamma item three  
  + * Delta item four
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  - bullet(-) "Beta item two\n"
  - bullet(-) "Gamma item three\n"
  - bullet(-) "Delta item four\n"
  + bullet(●) "Alpha item one\n"
  + bullet(○) "Beta item two\n"
  + bullet(■) "Gamma item three\n"
  + bullet(●) "Delta item four\n"
  ```


**W3 a new item one level deeper than the item before it, the pair** (input from cases.py, LI-001; the two runs agree
byte for byte):

- **new**: `insertText` of `\nDelta item new` at `Beta item two`'s end, `deleteParagraphBullets` over the new item, a
  tab put at its start, then `createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE over it, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + * Delta item new  
  ```

  The Doc's paragraphs:

  ```text
  + bullet(●, {"underline": false}) "Delta item new\n"
  ```


**W3 a new item one level deeper than the item before it, leading tabs** (input from cases.py, LI-001; the two runs
agree byte for byte):

- **new**: `insertText` of `\n\tDelta item new` at `Beta item two`'s end, then `createParagraphBullets`
  BULLET_DISC_CIRCLE_SQUARE over the new item and its tab, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Alpha item one  
  - - Beta item two  
  - - Gamma item three
  + * Alpha item one  
  + * Beta item two  
  + * 	Delta item new  
  + * Gamma item three
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  - bullet(-) "Beta item two\n"
  - bullet(-) "Gamma item three\n"
  + bullet(●) "Alpha item one\n"
  + bullet(●) "Beta item two\n"
  + bullet(●) "\tDelta item new\n"
  + bullet(●) "Gamma item three\n"
  ```


**W3 a nested ticked item unticked, the pair** (input from live.py: a task list whose ticked item is nested; the two
runs agree byte for byte):

- **untick**: R6's pair over the nested ticked item: `deleteParagraphBullets`, then `createParagraphBullets`
  BULLET_CHECKBOX, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  -   - [x] Beta task two  
  + - [ ] Beta task two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  ```


**W3 a nested ticked item unticked, leading tabs** (input from live.py: a task list whose ticked item is nested; the two
runs agree byte for byte):

- **untick**: `deleteParagraphBullets`, a tab put at the item's start for its depth, then `createParagraphBullets`
  BULLET_CHECKBOX over it and the tab, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  -   - [x] Beta task two  
  + - [ ] Beta task two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  ```


**W3 `Beta item two` of a bullet list made a box, the pair** (input from cases.py, LI-001; the two runs agree byte for
byte):

- **box**: `deleteParagraphBullets`, then `createParagraphBullets` BULLET_CHECKBOX, over the item, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Beta item two  
  + - [ ] Beta item two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Beta item two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta item two\n"
  ```


**W3 `Beta item two` of a bullet list made a box, leading tabs** (input from cases.py, LI-001; the two runs agree byte
for byte):

- **box**: `createParagraphBullets` BULLET_CHECKBOX over the item alone, no `deleteParagraphBullets`, one batch.
  Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - Alpha item one  
  - - Beta item two  
  - - Gamma item three
  + - [ ] Alpha item one  
  + - [ ] Beta item two  
  + - [ ] Gamma item three
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  - bullet(-) "Beta item two\n"
  - bullet(-) "Gamma item three\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "Alpha item one\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "Beta item two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "Gamma item three\n"
  ```


## W4: numbered lists

Asked: LI-002, LI-007 (starts at 5), LI-006 (`1)`): a new numbered item after the first, before the last, at the end; a
numbered item's words changed. Read back: the export's numbers.

Measured: 12 measurements, each on two Docs; the two runs agree in all 12. The file is [item-W4.json](item-W4.json).

Gathered from the file:

- W4 LI-002 an item's words changed, run A: md2gdoc reads the export after the last step as the file the edit gives:
  yes.
- W4 LI-007 an item's words changed, run A: md2gdoc reads the export after the last step as the file the edit gives:
  yes.
- W4 LI-006 an item's words changed, run A: md2gdoc reads the export after the last step as the file the edit gives:
  yes.

**W4 LI-002 a new item after the first** (input from cases.py, LI-002; the two runs agree byte for byte):

- **new**: `insertText` of `\nDelta item new` at the end of `Alpha item one`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 2. Beta item two  
  - 3. Gamma item three
  + 2. Delta item new  
  + 3. Beta item two  
  + 4. Gamma item three
  ```

  The Doc's paragraphs:

  ```text
  + bullet(DECIMAL) "Delta item new\n"
  ```


**W4 LI-002 a new item before the last** (input from cases.py, LI-002; the two runs agree byte for byte):

- **new**: `insertText` of `Delta item new\n` at the start of `Gamma item three`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 3. Gamma item three
  + 3. Delta item new  
  + 4. Gamma item three
  ```

  The Doc's paragraphs:

  ```text
  + bullet(DECIMAL) "Delta item new\n"
  ```


**W4 LI-002 a new item at the end** (input from cases.py, LI-002; the two runs agree byte for byte):

- **new**: `insertText` of `\nDelta item new` at the end of `Gamma item three`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 3. Gamma item three
  + 3. Gamma item three  
  + 4. Delta item new
  ```

  The Doc's paragraphs:

  ```text
  + bullet(DECIMAL) "Delta item new\n"
  ```


**W4 LI-002 an item's words changed** (input from cases.py, LI-002; the two runs agree byte for byte):

- **write**: `Beta item two` made `Beta item deux` in the file: the requests md2gdoc's plan_b plans. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 2. Beta item two  
  + 2. Beta item deux  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(DECIMAL) "Beta item two\n"
  + bullet(DECIMAL) "Beta item deux\n"
  ```


**W4 LI-007 a new item after the first** (input from cases.py, LI-007; the two runs agree byte for byte):

- **new**: `insertText` of `\nDelta item new` at the end of `Alpha item one`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 6. Beta item two
  + 6. Delta item new  
  + 7. Beta item two
  ```

  The Doc's paragraphs:

  ```text
  + bullet(DECIMAL) "Delta item new\n"
  ```


**W4 LI-007 a new item before the last** (input from cases.py, LI-007; the two runs agree byte for byte):

- **new**: `insertText` of `Delta item new\n` at the start of `Beta item two`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 6. Beta item two
  + 6. Delta item new  
  + 7. Beta item two
  ```

  The Doc's paragraphs:

  ```text
  + bullet(DECIMAL) "Delta item new\n"
  ```


**W4 LI-007 a new item at the end** (input from cases.py, LI-007; the two runs agree byte for byte):

- **new**: `insertText` of `\nDelta item new` at the end of `Beta item two`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 6. Beta item two
  + 6. Beta item two  
  + 7. Delta item new
  ```

  The Doc's paragraphs:

  ```text
  + bullet(DECIMAL) "Delta item new\n"
  ```


**W4 LI-007 an item's words changed** (input from cases.py, LI-007; the two runs agree byte for byte):

- **write**: `Beta item two` made `Beta item deux` in the file: the requests md2gdoc's plan_b plans. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 6. Beta item two
  + 6. Beta item deux
  ```

  The Doc's paragraphs:

  ```text
  - bullet(DECIMAL) "Beta item two\n"
  + bullet(DECIMAL) "Beta item deux\n"
  ```


**W4 LI-006 a new item after the first** (input from cases.py, LI-006; the two runs agree byte for byte):

- **new**: `insertText` of `\nDelta item new` at the end of `Alpha item one`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 2) Beta item two
  + 2) Delta item new  
  + 3) Beta item two
  ```

  The Doc's paragraphs:

  ```text
  + bullet(DECIMAL) "Delta item new\n"
  ```


**W4 LI-006 a new item before the last** (input from cases.py, LI-006; the two runs agree byte for byte):

- **new**: `insertText` of `Delta item new\n` at the start of `Beta item two`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 2) Beta item two
  + 2) Delta item new  
  + 3) Beta item two
  ```

  The Doc's paragraphs:

  ```text
  + bullet(DECIMAL) "Delta item new\n"
  ```


**W4 LI-006 a new item at the end** (input from cases.py, LI-006; the two runs agree byte for byte):

- **new**: `insertText` of `\nDelta item new` at the end of `Beta item two`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 2) Beta item two
  + 2) Beta item two  
  + 3) Delta item new
  ```

  The Doc's paragraphs:

  ```text
  + bullet(DECIMAL) "Delta item new\n"
  ```


**W4 LI-006 an item's words changed** (input from cases.py, LI-006; the two runs agree byte for byte):

- **write**: `Beta item two` made `Beta item deux` in the file: the requests md2gdoc's plan_b plans. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 2) Beta item two
  + 2) Beta item deux
  ```

  The Doc's paragraphs:

  ```text
  - bullet(DECIMAL) "Beta item two\n"
  + bullet(DECIMAL) "Beta item deux\n"
  ```


## W5: tables

Asked: TB-001 and a table of three columns: a row added and filled in one batch; a column added and filled; a column
deleted; a row deleted; a cell's words styled.

Measured: 10 measurements, each on two Docs; the two runs agree in all 10. The file is [item-W5.json](item-W5.json).

**W5 TB-001 a row added and filled** (input from cases.py, TB-001; the two runs agree byte for byte):

- **table**: `insertTableRow` below the last row, then `insertText` of each new cell's words, the last cell first, at
  the indexes an empty row's cells take, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + | delta cell | four |
  ```

  The Doc's paragraphs:

  ```text
  + cell 3,0: "delta cell\n"
  + cell 3,1: "four\n"
  ```


**W5 three columns a row added and filled** (input from live.py: a table of three columns; the two runs agree byte for
byte):

- **table**: `insertTableRow` below the last row, then `insertText` of each new cell's words, the last cell first, at
  the indexes an empty row's cells take, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + | delta cell | four | fourth |
  ```

  The Doc's paragraphs:

  ```text
  + cell 3,0: "delta cell\n"
  + cell 3,1: "four\n"
  + cell 3,2: "fourth\n"
  ```


**W5 TB-001 a column added and filled** (input from cases.py, TB-001; the two runs agree byte for byte):

- **table**: `insertTableColumn` right of the last column, then `insertText` of each new cell's words, the last row
  first, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | Name | Value |
  - | :---- | :---- |
  - | alpha cell | one |
  - | gamma cell | three |
  + | Name | Value | Extra |
  + | :---- | :---- | :---- |
  + | alpha cell | one | extra 1 |
  + | gamma cell | three | extra 2 |
  ```

  The Doc's paragraphs:

  ```text
  + cell 0,2: {bold}"Extra\n"
  + cell 1,2: "extra 1\n"
  + cell 2,2: "extra 2\n"
  ```


**W5 three columns a column added and filled** (input from live.py: a table of three columns; the two runs agree byte
for byte):

- **table**: `insertTableColumn` right of the last column, then `insertText` of each new cell's words, the last row
  first, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | Name | Value | Note |
  - | :---- | :---- | :---- |
  - | alpha cell | one | first |
  - | gamma cell | three | third |
  + | Name | Value | Note | Extra |
  + | :---- | :---- | :---- | :---- |
  + | alpha cell | one | first | extra 1 |
  + | gamma cell | three | third | extra 2 |
  ```

  The Doc's paragraphs:

  ```text
  + cell 0,3: {bold}"Extra\n"
  + cell 1,3: "extra 1\n"
  + cell 2,3: "extra 2\n"
  ```


**W5 TB-001 the last column deleted** (input from cases.py, TB-001; the two runs agree byte for byte):

- **table**: `deleteTableColumn` of the last column, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | Name | Value |
  - | :---- | :---- |
  - | alpha cell | one |
  - | gamma cell | three |
  + | Name |
  + | :---- |
  + | alpha cell |
  + | gamma cell |
  ```

  The Doc's paragraphs:

  ```text
  - cell 0,1: {bold}"Value\n"
  - cell 1,1: "one\n"
  - cell 2,1: "three\n"
  ```


**W5 three columns the last column deleted** (input from live.py: a table of three columns; the two runs agree byte for
byte):

- **table**: `deleteTableColumn` of the last column, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | Name | Value | Note |
  - | :---- | :---- | :---- |
  - | alpha cell | one | first |
  - | gamma cell | three | third |
  + | Name | Value |
  + | :---- | :---- |
  + | alpha cell | one |
  + | gamma cell | three |
  ```

  The Doc's paragraphs:

  ```text
  - cell 0,2: {bold}"Note\n"
  - cell 1,2: "first\n"
  - cell 2,2: "third\n"
  ```


**W5 TB-001 the first body row deleted** (input from cases.py, TB-001; the two runs agree byte for byte):

- **table**: `deleteTableRow` of row 1, the first under the header, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | alpha cell | one |
  ```

  The Doc's paragraphs:

  ```text
  - cell 1,0: "alpha cell\n"
  - cell 1,1: "one\n"
  - cell 2,0: "gamma cell\n"
  - cell 2,1: "three\n"
  + cell 1,0: "gamma cell\n"
  + cell 1,1: "three\n"
  ```


**W5 three columns the first body row deleted** (input from live.py: a table of three columns; the two runs agree byte
for byte):

- **table**: `deleteTableRow` of row 1, the first under the header, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | alpha cell | one | first |
  ```

  The Doc's paragraphs:

  ```text
  - cell 1,0: "alpha cell\n"
  - cell 1,1: "one\n"
  - cell 1,2: "first\n"
  - cell 2,0: "gamma cell\n"
  - cell 2,1: "three\n"
  - cell 2,2: "third\n"
  + cell 1,0: "gamma cell\n"
  + cell 1,1: "three\n"
  + cell 1,2: "third\n"
  ```


**W5 TB-001 a cell's words made bold** (input from cases.py, TB-001; the two runs agree byte for byte):

- **table**: `updateTextStyle` `bold` over `alpha cell`, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | alpha cell | one |
  + | **alpha cell** | one |
  ```

  The Doc's paragraphs:

  ```text
  - cell 1,0: "alpha cell\n"
  + cell 1,0: {bold}"alpha cell\n"
  ```


**W5 three columns a cell's words made bold** (input from live.py: a table of three columns; the two runs agree byte for
byte):

- **table**: `updateTextStyle` `bold` over `alpha cell`, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | alpha cell | one | first |
  + | **alpha cell** | one | first |
  ```

  The Doc's paragraphs:

  ```text
  - cell 1,0: "alpha cell\n"
  + cell 1,0: {bold}"alpha cell\n"
  ```


## W2: new units beside blocks, a unit first, a block deleted, the last paragraph, the footer

Asked: A new paragraph after a heading, a code block, a table, a quote, a rule, an image, each with the empty paragraph
the import puts there; a paragraph first in the Doc; a heading made a paragraph; a code block that a heading or a code
block follows deleted (CB-351, CB-024); the Doc's last paragraph deleted; the footer created on a Doc with none and
removed.

Measured: 12 measurements, each on two Docs; the two runs agree in all 12. The file is [item-W2.json](item-W2.json).

Gathered from the file:

- W2 a new paragraph after a heading, HD-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- W2 a new paragraph after a code block, CB-001, run A: md2gdoc reads the export after the last step as the file the
  edit gives: yes.
- W2 a new paragraph after a table, TB-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- W2 a new paragraph after a quote, BQ-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- W2 a new paragraph after a rule, TH-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- W2 a new paragraph after an image, IM-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- W2 a paragraph first in the Doc, PA-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- W2 a heading made a paragraph, HD-001, run A: md2gdoc reads the export after the last step as the file the edit gives:
  no.
- W2 a code block deleted whose closing mark a heading shares, CB-351, run A: md2gdoc reads the export after the last
  step as the file the edit gives: yes.
- W2 a code block deleted that a code block follows, CB-024, run A: md2gdoc reads the export after the last step as the
  file the edit gives: no.
- W2 the Doc's last paragraph deleted, PA-001, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.

**W2 a new paragraph after a heading, HD-001** (input from cases.py, HD-001; the two runs agree byte for byte):

- **new**: `insertText` of `Delta para words.\n\n` at the start of `Para after the block.`: the new paragraph and the
  empty paragraph after it, as the import puts them, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + Delta para words.
  + 
  ```

  The Doc's paragraphs:

  ```text
  + "Delta para words.\n"
  + "\n"
  ```


**W2 a new paragraph after a code block, CB-001** (input from cases.py, CB-001; the two runs agree byte for byte):

- **new**: `insertText` of `Delta para words.\n\n` at the start of `Para after the block.`: the new paragraph and the
  empty paragraph after it, as the import puts them, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + Delta para words.
  + 
  ```

  The Doc's paragraphs:

  ```text
  + "Delta para words.\n"
  + "\n"
  ```


**W2 a new paragraph after a table, TB-001** (input from cases.py, TB-001; the two runs agree byte for byte):

- **new**: `insertText` of `Delta para words.\n\n` at the start of `Para after the block.`: the new paragraph and the
  empty paragraph after it, as the import puts them, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + Delta para words.
  + 
  ```

  The Doc's paragraphs:

  ```text
  + "Delta para words.\n"
  + "\n"
  ```


**W2 a new paragraph after a quote, BQ-001** (input from cases.py, BQ-001; the two runs agree byte for byte):

- **new**: `insertText` of `Delta para words.\n\n` at the start of `Para after the block.`: the new paragraph and the
  empty paragraph after it, as the import puts them, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + Delta para words.
  + 
  ```

  The Doc's paragraphs:

  ```text
  + "Delta para words.\n"
  + "\n"
  ```


**W2 a new paragraph after a rule, TH-001** (input from cases.py, TH-001; the two runs agree byte for byte):

- **new**: `insertText` of `Delta para words.\n\n` at the start of `Para after the block.`: the new paragraph and the
  empty paragraph after it, as the import puts them, one batch. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + Delta para words.
  + 
  ```

  The Doc's paragraphs:

  ```text
  + "Delta para words.\n"
  + "\n"
  ```


**W2 a new paragraph after an image, IM-001** (input from cases.py, IM-001; the two runs agree byte for byte):

- **new**: `insertText` of `Delta para words.\n\n` at the start of `Para after the block.`: the new paragraph and the
  empty paragraph after it, as the import puts them, one batch. Applied.
  The model gives the same Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  + Delta para words.
  + 
  ```

  The Doc's paragraphs:

  ```text
  + "Delta para words.\n"
  + "\n"
  ```


**W2 a paragraph first in the Doc, PA-001** (input from cases.py, PA-001; the two runs agree byte for byte):

- **new**: `insertText` of `Delta first words.\n\n` at index 1, with the empty paragraph after it. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + Delta first words.
  + 
  ```

  The Doc's paragraphs:

  ```text
  + "Delta first words.\n"
  + "\n"
  ```


**W2 a heading made a paragraph, HD-001** (input from cases.py, HD-001; the two runs agree byte for byte):

- **paragraph**: one batch: `updateParagraphStyle` NORMAL_TEXT over `Alpha heading here`, then `insertText` of `\n` at
  its newline, the empty paragraph a paragraph has after it. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  - 
  - ## **Alpha heading here**
  + Para before the block.  
  + Alpha heading here
  ```

  The Doc's paragraphs:

  ```text
  - HEADING_2 "Alpha heading here\n"
  + "Alpha heading here\n"
  + "\n"
  ```


**W2 a code block deleted whose closing mark a heading shares, CB-351** (input from cases.py, CB-351; the two runs agree
byte for byte):

- **delete**: `deleteContentRange` from the empty paragraph after `Para before the block.` to the first character of
  `A heading`, the code block's closing mark with it. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 
  - ```py
  - alpha = 1
  - beta = 2
  - gamma = 3
  - ```
  ```

  The Doc's paragraphs:

  ```text
  - "\n"
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  - HEADING_2 {foregroundColor}"\ue907""A heading\n"
  + HEADING_2 "A heading\n"
  ```


**W2 a code block deleted that a code block follows, CB-024** (input from cases.py, CB-024; the two runs agree byte for
byte):

- **delete**: `deleteContentRange` from the start of `alpha = 1`'s paragraph to the start of `gamma = 3`'s, the first
  block's closing mark with it. Refused: HTTP 400,
  `Invalid requests[0].deleteContentRange: Invalid deletion range. Cannot delete the requested range.`
  The model refuses the batch, as Google did.
  The export and the Doc's paragraphs are as before.

**W2 the Doc's last paragraph deleted, PA-001** (input from cases.py, PA-001; the two runs agree byte for byte):

- **delete**: `deleteContentRange` from `beta line two`'s newline to the body's last newline, which stays: the empty
  paragraph and `Para after the block.` gone. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - 
  - Para after the block.
  ```

  The Doc's paragraphs:

  ```text
  - "\n"
  - "Para after the block.\n"
  ```


**W2 the footer created on a Doc with none, then removed, PA-001** (input from cases.py, PA-001; the two runs agree byte
for byte):

- **footer on**: the footer md2gdoc writes (its label, then the time, the file's path and the Doc's link as three items)
  put after the file's text: the requests md2gdoc's plan_b plans. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + Read-only Footer For Sync
  + 
  + * md2gdoc sync last change: 0000-00-00 00:00am ZZZ
  + 
  + `case.md`  
  + https\://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + "Read-only Footer For Sync\n"
  + "\n"
  + bullet(●, {"underline": false}) "md2gdoc sync last change: 0000-00-00 00:00am ZZZ\n"
  + {Roboto Mono}"case.md\n"
  + "https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit\n"
  ```

- **footer off**: the footer taken out of the file again: the requests md2gdoc's plan_b plans on the Doc as read. Not
  sent: md2gdoc's plan_b finds no change to write.
- **footer off by a range**: only where the writer planned none: `deleteContentRange` from `Para after the block.`'s
  newline to the body's last newline. Not sent: md2gdoc reads no footer in the export.

## W9: an unticked item's later life

Asked: After an untick by the pair, a word changed in the item, a new item after it, the item ticked again; on TL-001
and on an ordered task list. Read back: the item's listId against its neighbours'.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [item-W9.json](item-W9.json).

Gathered from the file:

- W9 TL-001: untick, a word, a new item, the tick again, run A: the items before: `Alpha task one` LIST_1 level 0,
  `Beta task two` LIST_1 level 0, `Gamma task three` LIST_1 level 0; after `untick`: `Alpha task one` LIST_1 level 0,
  `Beta task two` LIST_2 level 0, `Gamma task three` LIST_1 level 0; after `word`: `Alpha task one` LIST_1 level 0,
  `Beta task deux` LIST_2 level 0, `Gamma task three` LIST_1 level 0; after `new item`: `Alpha task one` LIST_1 level 0,
  `Beta task deux` LIST_2 level 0, `Delta task new` LIST_2 level 0, `Gamma task three` LIST_1 level 0; after `tick`:
  `Alpha task one` LIST_1 level 0, `[x] Beta task deux` LIST_2 level 0, `Delta task new` LIST_2 level 0,
  `Gamma task three` LIST_1 level 0.
- W9 an ordered task list: untick, a word, a new item, the tick again, run A: the items before: `Alpha task one` LIST_1
  level 0, `Beta task two` LIST_1 level 0, `Gamma task three` LIST_1 level 0; after `untick`: `Alpha task one` LIST_1
  level 0, `Beta task two` LIST_2 level 0, `Gamma task three` LIST_1 level 0; after `word`: `Alpha task one` LIST_1
  level 0, `Beta task deux` LIST_2 level 0, `Gamma task three` LIST_1 level 0; after `new item`: `Alpha task one` LIST_1
  level 0, `Beta task deux` LIST_2 level 0, `Delta task new` LIST_2 level 0, `Gamma task three` LIST_1 level 0; after
  `tick`: `Alpha task one` LIST_1 level 0, `[x] Beta task deux` LIST_2 level 0, `Delta task new` LIST_2 level 0,
  `Gamma task three` LIST_1 level 0.

**W9 TL-001: untick, a word, a new item, the tick again** (input from cases.py, TL-001; the two runs agree byte for
byte):

- **untick**: R6's pair over `Beta task two`: `deleteParagraphBullets`, then `createParagraphBullets` BULLET_CHECKBOX,
  its newline left out. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Beta task two  
  + - [ ] Beta task two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  ```

- **word**: `two` made `deux` in the export taken as the file: the requests md2gdoc's plan_b plans. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [ ] Beta task two  
  + - [ ] Beta task deux  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task deux\n"
  ```

- **new item**: a new open item `Delta task new` after it in the export taken as the file: the requests md2gdoc's plan_b
  plans. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + - [ ] Delta task new  
  ```

  The Doc's paragraphs:

  ```text
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Delta task new\n"
  ```

- **tick**: `Beta task deux` ticked in the export taken as the file: the requests md2gdoc's plan_b plans (the literal
  form under `tick: literal`). Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [ ] Beta task deux  
  + - [ ] \[x\] Beta task deux  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task deux\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "[x] Beta task deux\n"
  ```


**W9 an ordered task list: untick, a word, a new item, the tick again** (input from live.py: an ordered task list, its
middle item ticked; the two runs agree byte for byte):

- **untick**: R6's pair over `Beta task two`: `deleteParagraphBullets`, then `createParagraphBullets` BULLET_CHECKBOX,
  its newline left out. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Beta task two  
  + - [ ] Beta task two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  ```

- **word**: `two` made `deux` in the export taken as the file: the requests md2gdoc's plan_b plans. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [ ] Beta task two  
  + - [ ] Beta task deux  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task deux\n"
  ```

- **new item**: a new open item `Delta task new` after it in the export taken as the file: the requests md2gdoc's plan_b
  plans. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + - [ ] Delta task new  
  ```

  The Doc's paragraphs:

  ```text
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Delta task new\n"
  ```

- **tick**: `Beta task deux` ticked in the export taken as the file: the requests md2gdoc's plan_b plans (the literal
  form under `tick: literal`). Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [ ] Beta task deux  
  + - [ ] \[x\] Beta task deux  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task deux\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "[x] Beta task deux\n"
  ```


## W6: the literal form of a code block, rule and quote

Asked: A new code block, rule and quote by the literal form after one newline behind a plain paragraph, and after two; a
literal block holding a blank line and lines opening with a space or a tab; on PA-001 and CB-001; then a word changed
inside each, by the requests md2gdoc's plan_b plans.

Measured: 8 measurements, each on two Docs; the two runs agree in all 8. The file is [item-W6.json](item-W6.json).

**W6 a rule by the literal form after one newline, PA-001** (input from cases.py, PA-001; the two runs agree byte for
byte):

- **literal**: `insertText` of `\n---` at the end of `Para before the block.`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the block.  
  + \---
  ```

  The Doc's paragraphs:

  ```text
  + "---\n"
  ```

- **word**: `Para before the block.` made `Para before the blok.` in the export taken as the file: the requests
  md2gdoc's plan_b plans on the Doc as read. Not sent: md2gdoc's plan_b writes it by the whole replace: hole W8 of
  PD-005: a paragraph the Doc holds as lines joined by a hard break.

**W6 a quote by the literal form after one newline, PA-001** (input from cases.py, PA-001; the two runs agree byte for
byte):

- **literal**: `insertText` of `\n> Delta quote words` at the end of `Para before the block.`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the block.  
  + \> Delta quote words
  ```

  The Doc's paragraphs:

  ```text
  + "> Delta quote words\n"
  ```

- **word**: `Delta quote words` made `Delta quote wordz` in the export taken as the file: the requests md2gdoc's plan_b
  plans on the Doc as read. Not sent: md2gdoc's plan_b writes it by the whole replace: hole W8 of PD-005: a paragraph
  the Doc holds as lines joined by a hard break.

**W6 a rule by the literal form after two newlines, PA-001** (input from cases.py, PA-001; the two runs agree byte for
byte):

- **literal**: `insertText` of `\n\n---` at the end of `Para before the block.`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + \---
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + "---\n"
  ```

- **word**: `Para before the block.` made `Para before the blok.` in the export taken as the file: the requests
  md2gdoc's plan_b plans on the Doc as read. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the blok.
  ```

  The Doc's paragraphs:

  ```text
  - "Para before the block.\n"
  + "Para before the blok.\n"
  ```


**W6 a quote by the literal form after two newlines, PA-001** (input from cases.py, PA-001; the two runs agree byte for
byte):

- **literal**: `insertText` of `\n\n> Delta quote words` at the end of `Para before the block.`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + \> Delta quote words
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + "> Delta quote words\n"
  ```

- **word**: `Delta quote words` made `Delta quote wordz` in the export taken as the file: the requests md2gdoc's plan_b
  plans on the Doc as read. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - \> Delta quote words
  + \> Delta quote wordz
  ```

  The Doc's paragraphs:

  ```text
  - "> Delta quote words\n"
  + "> Delta quote wordz\n"
  ```


**W6 a literal code block holding a blank line and lines opening with a space and a tab, PA-001** (input from cases.py,
PA-001; the two runs agree byte for byte):

- **literal**: `insertText` of `\n```\nalpha = 1\n\n beta = 2\n\tgamma = 3\n```` at the end of `Para before the block.`.
  Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the block.  
  + \`\`\`  
  + alpha \= 1
  + 
  +  beta \= 2  
  + 	gamma \= 3  
  + \`\`\`
  ```

  The Doc's paragraphs:

  ```text
  + "```\n"
  + "alpha = 1\n"
  + "\n"
  + " beta = 2\n"
  + "\tgamma = 3\n"
  + "```\n"
  ```

- **word**: `alpha = 1` made `delta = 1` in the export taken as the file: the requests md2gdoc's plan_b plans. Not sent:
  md2gdoc's plan_b writes it by the whole replace: hole W8 of PD-005: a paragraph the Doc holds as lines joined by a
  hard break.

**W6 a code block by the literal form after one newline, PA-001** (input from cases.py, PA-001; the two runs agree byte
for byte):

- **literal**: `insertText` of `\n```python\nqq = 1\n```` at the end of `Para before the block.`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the block.  
  + \`\`\`python  
  + qq \= 1  
  + \`\`\`
  ```

  The Doc's paragraphs:

  ```text
  + "```python\n"
  + "qq = 1\n"
  + "```\n"
  ```

- **word**: `qq` made `rr` in the export taken as the file: the requests md2gdoc's plan_b plans on the Doc as read. Not
  sent: md2gdoc's plan_b writes it by the whole replace: hole W8 of PD-005: a paragraph the Doc holds as lines joined by
  a hard break.

**W6 a code block by the literal form after two newlines, PA-001** (input from cases.py, PA-001; the two runs agree byte
for byte):

- **literal**: `insertText` of `\n\n```python\nqq = 1\n```` at the end of `Para before the block.`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  + 
  + \`\`\`python  
  + qq \= 1  
  + \`\`\`
  ```

  The Doc's paragraphs:

  ```text
  + "\n"
  + "```python\n"
  + "qq = 1\n"
  + "```\n"
  ```

- **word**: `qq` made `rr` in the export taken as the file: the requests md2gdoc's plan_b plans on the Doc as read. Not
  sent: md2gdoc's plan_b writes it by the whole replace: hole W8 of PD-005: a paragraph the Doc holds as lines joined by
  a hard break.

**W6 a code block by the literal form after one newline behind the paragraph after a code block, CB-001** (input from
cases.py, CB-001; the two runs agree byte for byte):

- **literal**: `insertText` of `\n```python\nqq = 1\n```` at the end of `Para after the block.`. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para after the block.
  + Para after the block.  
  + \`\`\`python  
  + qq \= 1  
  + \`\`\`
  ```

  The Doc's paragraphs:

  ```text
  + "```python\n"
  + "qq = 1\n"
  + "```\n"
  ```

- **word**: `qq` made `rr` in the export taken as the file: the requests md2gdoc's plan_b plans. Not sent: md2gdoc's
  plan_b writes it by the whole replace: hole W8 of PD-005: a paragraph the Doc holds as lines joined by a hard break.

## W8: footnotes, an image line, hard breaks

Asked: A footnote's words changed; a footnote deleted without its paragraph; a new footnote by createFootnote then
insertText in its segment by a second batch, and that second batch refused; the literal form of an image line; a hard
break (U+000B) in an item and in a cell.

Measured: 7 measurements, each on two Docs; the two runs agree in all 7. The file is [item-W8.json](item-W8.json).

**W8 a footnote's words changed, FN-001** (input from cases.py, FN-001; the two runs agree byte for byte):

- **word**: `beta` of the footnote's text made `delta`: `deleteContentRange` and `insertText` in the footnote's segment.
  Applied.
  The model does not take a footnote's segment.

  The export:

  ```text
  - [^1]: The beta footnote text.
  + [^1]: The delta footnote text.
  ```


**W8 a footnote deleted without its paragraph, FN-001** (input from cases.py, FN-001; the two runs agree byte for byte):

- **delete**: `deleteContentRange` of the footnote reference alone. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - A line with an alpha note[^1] in it.
  + A line with an alpha note in it.
  - 
  - [^1]: The beta footnote text.
  ```

  The Doc's paragraphs:

  ```text
  - "A line with an alpha note"<footnoteReference>" in it.\n"
  + "A line with an alpha note in it.\n"
  ```


**W8 a new footnote and its text by a second batch, PA-001** (input from cases.py, PA-001; the two runs agree byte for
byte):

- **footnote**: `createFootnote` at the index after `Alpha line one`'s `one`. Applied, with the reply
  `{"createFootnote": {"footnoteId": "OBJECT_1"}}`.
  The model does not take createFootnote.

  The export:

  ```text
  - Alpha line one beta line two
  + Alpha line one[^1] beta line two
  + 
  + [^1]:  
  ```

  The Doc's paragraphs:

  ```text
  - "Alpha line one beta line two\n"
  + "Alpha line one"<footnoteReference>" beta line two\n"
  ```

- **text**: a second batch: `insertText` of `Delta note words.` in the new footnote's segment, before its last newline.
  Applied.
  The model does not take a footnote's segment.

  The export:

  ```text
  - [^1]:  
  + [^1]:  Delta note words.
  ```


**W8 a new footnote whose second batch is refused, PA-001** (input from cases.py, PA-001; the two runs agree byte for
byte):

- **footnote**: `createFootnote` at the index after `Alpha line one`'s `one`. Applied, with the reply
  `{"createFootnote": {"footnoteId": "OBJECT_1"}}`.
  The model does not take createFootnote.

  The export:

  ```text
  - Alpha line one beta line two
  + Alpha line one[^1] beta line two
  + 
  + [^1]:  
  ```

  The Doc's paragraphs:

  ```text
  - "Alpha line one beta line two\n"
  + "Alpha line one"<footnoteReference>" beta line two\n"
  ```

- **text**: a second batch Google must refuse: `insertText` in the new footnote's segment at an index 50 past its end.
  Refused: HTTP 400,
  `Invalid requests[0].insertText: Index 51 must be less than the end index of the referenced segment, 2.`
  The model does not take a footnote's segment.
  The export and the Doc's paragraphs are as before.

**W8 the literal form of an image line, PA-001** (input from cases.py, PA-001; the two runs agree byte for byte):

- **literal**: `insertText` of `\n![delta image](https://example.com/delta.png)` at the end of `Para before the block.`:
  text, which Google fetches nothing for. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the block.  
  + \!\[delta image\](https\://example.com/delta.png)
  ```

  The Doc's paragraphs:

  ```text
  + "![delta image](https://example.com/delta.png)\n"
  ```


**W8 a hard break in an item, LI-001** (input from cases.py, LI-001; the two runs agree byte for byte):

- **break**: `insertText` of `\u000bsecond line` at the end of `Alpha item one`'s words. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  +   second line  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  + bullet(-) "Alpha item one\u000bsecond line\n"
  ```


**W8 a hard break in a cell, TB-001** (input from cases.py, TB-001; the two runs agree byte for byte):

- **break**: `insertText` of `\u000bsecond line` at the end of `alpha cell`'s words. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - | alpha cell | one |
  + | alpha cellsecond line | one |
  ```

  The Doc's paragraphs:

  ```text
  - cell 1,0: "alpha cell\n"
  + cell 1,0: "alpha cell\u000bsecond line\n"
  ```


## W7: a hand edit beside md2gdoc's batch

Asked: A hand edit, the recorder's own API edit standing for the person, between md2gdoc's settled read and its batch
and right after it, md2gdoc's own sync run (requiredRevisionId); the same two with targetRevisionId, by the recorder's
own batches.

Measured: 4 measurements, each on two Docs; the two runs agree in all 4. The file is [item-W7.json](item-W7.json).

**W7 a hand edit between md2gdoc's read and its batch** (input from cases.py, PA-001; the two runs agree byte for byte):

- What PD-005 says the run does: R1's retry rule: the batch refused, the sync begun again, both changes in the file and
  the Doc.
- **write**: `Alpha line one` made `Alpha line uno` in the file, then `md2gdoc sync`; between its settled read and its
  batch the recorder's own API edit stands for a person: `before` of `Para before the block.` made `Handed`. Exit 0; the
  way: requests; 4 requests in 2 batches; the closing check: not run: Google refused the batch; the Doc reads as the
  file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - Alpha line one
  + Alpha line uno
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para before the block.
  + Para Handed the block.
  ```

  The export:

  ```text
  - Para before the block.
  + Para Handed the block.
  - Alpha line one beta line two
  + Alpha line uno beta line two
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**W7 a hand edit right after md2gdoc's batch** (input from cases.py, PA-001; the two runs agree byte for byte):

- What PD-005 says the run does: the state kept as written; the next sync merges the hand edit by R7.
- **write**: `Alpha line one` made `Alpha line uno` in the file, then `md2gdoc sync`; right after its batch the
  recorder's own API edit stands for a person: `before` of `Para before the block.` made `Handed`. Exit 0; the way:
  requests; 2 requests in 1 batch; the closing check: passed; the Doc reads as the file after: no.

  What md2gdoc printed:

  ```text
  the Doc changed again right after this write, by another writer: case.md.gdoc.json keeps the last sync's texts, so the
       next sync merges that change
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - Alpha line one
  + Alpha line uno
  ```

  The export:

  ```text
  - Para before the block.
  + Para Handed the block.
  - Alpha line one beta line two
  + Alpha line uno beta line two
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; quiet: NO.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para before the block.
  + Para Handed the block.
  ```

- **Doc edit**: a word changed in the Doc by the API, `block` of `Para after the block.` made `Edited`, one batch
  (deleteContentRange, insertText). Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```

- **carry**: `md2gdoc sync`: it must carry the Doc's edit, `Edited`, into the file. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the Doc reads as the file after: yes; the Doc's edit carried: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk: pulled, nothing to push
  ```

  What md2gdoc wrote to the file:

  ```text
  - Para after the block.
  + Para after the Edited.
  ```


**W7 targetRevisionId, the other edit sent between the read and the batch** (input from cases.py, PA-001; the two runs
agree byte for byte):

- **stale**: `one` of `Alpha line one` made `uno` (`deleteContentRange`, `insertText`) with `targetRevisionId` the
  revision read before; between the read and it, the other edit with no write control: `before` of
  `Para before the block.` made `Handed`. Applied. The other edit, sent first: applied.
  The model gives another Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  - Para before the block.
  + Para Handed the block.
  - Alpha line one beta line two
  + Alpha line uno beta line two
  ```

  The Doc's paragraphs:

  ```text
  - "Para before the block.\n"
  + "Para Handed the block.\n"
  - "Alpha line one beta line two\n"
  + "Alpha line uno beta line two\n"
  ```


**W7 targetRevisionId, the other edit sent right after the batch** (input from cases.py, PA-001; the two runs agree byte
for byte):

- **overtaken**: `one` of `Alpha line one` made `uno` with `targetRevisionId` the revision read before; right after it,
  the other edit with no write control: `before` of `Para before the block.` made `Handed`. Applied. The other edit,
  sent after: applied.
  The model gives another Doc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  - Para before the block.
  + Para Handed the block.
  - Alpha line one beta line two
  + Alpha line uno beta line two
  ```

  The Doc's paragraphs:

  ```text
  - "Para before the block.\n"
  + "Para Handed the block.\n"
  - "Alpha line one beta line two\n"
  + "Alpha line uno beta line two\n"
  ```


## W1: a ticked item split, and a named range over one

Asked: W1 (d) a ticked item split in its middle by insertText "\n"; (e) replaceNamedRangeContent over a ticked item's
text. Read back: the export and documents.get.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [item-W1.json](item-W1.json).

**W1 (d) a ticked item split in its middle** (input from cases.py, TL-001; the two runs agree byte for byte):

- **split**: `insertText` of `\n` after `Beta task`, in the ticked item's middle. Applied.
  The model gives the same Doc and the same export.

  The export:

  ```text
  - - [x] Beta task two  
  + - [x] Beta task  
  + - [ ]  two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) " two\n"
  ```


**W1 (e) replaceNamedRangeContent over a ticked item's words** (input from cases.py, TL-001; the two runs agree byte for
byte):

- **named range**: one batch: `createNamedRange` `w1e` over `Beta task two`, then `replaceNamedRangeContent` of it with
  `Beta task zeta`. Applied, with the reply `{"createNamedRange": {"namedRangeId": "NAMED_RANGE"}}`.
  The model does not take createNamedRange.

  The export:

  ```text
  - - [x] Beta task two  
  + - [x] Beta task zeta  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task zeta\n"
  ```


## B1: the block rewrite as md2gdoc plans it

Asked: The block rewrite as md2gdoc plans it, for the record's md edits whose refusal names its shapes: a run of
paragraphs and headings, an emptied unit made normal, a flat list and a numbered list rebuilt, a code block rewritten
(U+E907 put in), a code block deleted before a code block, a hard break in a paragraph. Four by md2gdoc's own sync with
the guard of the block rewrite off for the run alone, with the closing check's verdict and a second sync that must be
quiet; the rest by the batch md2gdoc's push plans, sent by the recorder, the closing check computed on the read after
it.

Measured: 15 measurements, each on two gdocs; the two runs agree in all 15. The file is [item-B1.json](item-B1.json).

Gathered from the file:

- B1 CB-024 F22, a code block deleted before a code block, run A: md2gdoc reads the export after the last step as the
  file the edit gives: yes.
- B1 LI-002 F07, a numbered list rebuilt, two items joined, run A: md2gdoc reads the export after the last step as the
  file the edit gives: yes.
- B1 EM-521 F01, a word changed in a paragraph of styled words, run A: md2gdoc reads the export after the last step as
  the file the edit gives: no.
- B1 AL-001 F29, a new paragraph of marks, links and an emoji, run A: md2gdoc reads the export after the last step as
  the file the edit gives: yes.
- B1 LK-001 F03, a line added after a link line, a link in the new words, run A: md2gdoc reads the export after the last
  step as the file the edit gives: yes.
- B1 CB-001 F21, a new code block at the end, U+E907 put in, run A: md2gdoc reads the export after the last step as the
  file the edit gives: no.
- B1 HD-001 F32, a heading's level changed, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- B1 HD-005 F03, a heading added after a bold heading, run A: md2gdoc reads the export after the last step as the file
  the edit gives: yes.
- B1 LI-001 F37, two items of a `-` list swapped, the list rebuilt, run A: md2gdoc reads the export after the last step
  as the file the edit gives: yes.
- B1 CB-028 F03, a line added inside an indented code block, run A: md2gdoc reads the export after the last step as the
  file the edit gives: no.
- B1 PA-001, a hard break in a paragraph, run A: md2gdoc reads the export after the last step as the file the edit
  gives: yes.
- B1 CB-023 F22, a run of paragraphs: a code block with no blank lines around it deleted, run A: `write`: md2gdoc's
  closing check passed; `write`: the model gives the same gdoc and the same export; `second sync`: quiet yes.
- B1 AL-001 F31, a paragraph made a `-` item, a flat list, run A: `write`: md2gdoc's closing check passed; `write`: the
  model gives the same gdoc and the same export; `second sync`: quiet yes.
- B1 CB-001 F41, everything deleted, the emptied unit made a plain paragraph, run A: `write`: md2gdoc's closing check
  passed; `write`: the model gives the same gdoc and the same export; `second sync`: quiet yes.
- B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten, U+E907 put in, run A: `write`:
  md2gdoc's closing check not run: Google refused the batch; `write`: the model refuses the batch, as Google did;
  `second sync`: md2gdoc's closing check not run: Google refused the batch; `second sync`: quiet NO; `second sync`: the
  model refuses the batch, as Google did.
- B1 CB-024 F22, a code block deleted before a code block, run A: `rewrite`: md2gdoc's closing check passed.
- B1 LI-002 F07, a numbered list rebuilt, two items joined, run A: `rewrite`: md2gdoc's closing check passed.
- B1 EM-521 F01, a word changed in a paragraph of styled words, run A: `rewrite`: md2gdoc's closing check passed.
- B1 AL-001 F29, a new paragraph of marks, links and an emoji, run A: `rewrite`: md2gdoc's closing check passed.
- B1 LK-001 F03, a line added after a link line, a link in the new words, run A: `rewrite`: md2gdoc's closing check
  passed.
- B1 HD-001 F32, a heading's level changed, run A: `rewrite`: md2gdoc's closing check passed.
- B1 HD-005 F03, a heading added after a bold heading, run A: `rewrite`: md2gdoc's closing check passed.
- B1 LI-001 F37, two items of a `-` list swapped, the list rebuilt, run A: `rewrite`: md2gdoc's closing check passed.
- B1 CB-028 F03, a line added inside an indented code block, run A: `rewrite`: md2gdoc's closing check failed: unit 2,
  para '\\`\\`\\`python\nalpha = 1\nADDEDLINE = 9\nbeta = 2\ngamma = 3\n\\`\\`'.

**B1 CB-023 F22, a run of paragraphs: a code block with no blank lines around it deleted** (input from cases.py, CB-023;
the edit the record's; the two runs agree byte for byte):

- What PD-005 says the run does: PD-006's block rewrite, one batch; the closing check passes; the second sync quiet.
- Offline, the model of a gdoc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F22 of CB-023 (delete a whole fenced block, its fence lines included), then
  `md2gdoc sync` with the block rewrite's guard off. Exit 0; the way: requests; 11 requests in 1 batch; the closing
  check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 11 requests, a block rewrite of the run of 3 units from 'Para before the block.'
  ```

  The edit made in the file:

  ````text
  - ```python
  - alpha = 1
  - beta = 2
  - gamma = 3
  - ```
  ````

  The export:

  ````text
  - Para before the block.
  - 
  - ```py
  - alpha = 1
  - beta = 2
  - gamma = 3
  - ```
  - 
  - Para after the block.
  + Para before the block. Para after the block.
  ````

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```


**B1 AL-001 F31, a paragraph made a `-` item, a flat list** (input from cases.py, AL-001; the edit the record's; the two
runs agree byte for byte):

- What PD-005 says the run does: PD-006's block rewrite, one batch; the closing check passes; the second sync quiet.
- Offline, the model of a gdoc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F31 of AL-001 (the prose paragraph made a list item), then `md2gdoc sync` with the
  block rewrite's guard off. Exit 0; the way: requests; 12 requests in 1 batch; the closing check: passed; the gdoc 
  reads
  as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 12 requests, a block rewrite of the paragraph from 'Para before the block.'
  ```

  The edit made in the file:

  ```text
  - Para before the block.
  + - Para before the block.
  ```

  The export:

  ```text
  - Para before the block.
  + - Para before the block.
  ```

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```


**B1 CB-001 F41, everything deleted, the emptied unit made a plain paragraph** (input from cases.py, CB-001; the edit
the record's; the two runs agree byte for byte):

- What PD-005 says the run does: PD-006's block rewrite, one batch; the closing check passes; the second sync quiet.
- Offline, the model of a gdoc syncs the first file edit by: requests; run A matches it in the way, the file and the
  export.
- **write**: the record's file edit F41 of CB-001 (delete everything), then `md2gdoc sync` with the block rewrite's
  guard off. Exit 0; the way: requests; 4 requests in 1 batch; the closing check: passed; the gdoc reads as the file
  after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 4 requests, a block rewrite of the run of 3 units from 'Para before the block.'
  ```

  The edit made in the file:

  ````text
  - Para before the block.
  - ```python
  - alpha = 1
  - beta = 2
  - gamma = 3
  - ```
  - 
  - Para after the block.
  - 
  ````

  The export:

  ````text
  - Para before the block.
  - ```py
  - alpha = 1
  - beta = 2
  - gamma = 3
  - ```
  - 
  - Para after the block.
  ````

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written;
  the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```


**B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten, U+E907 put in** (input from
cases.py, CB-001; the edit the record's; the two runs agree byte for byte):

- What PD-005 says the run does: PD-006's block rewrite, one batch; the closing check passes; the second sync quiet.
- Offline, the model of a gdoc syncs the first file edit by: requests; run A DIFFERS from it in the way: live exit 3,
  offline requests; the export after.
- **write**: the record's file edit F15 of CB-001 (join a prose line to the next line that holds text, whatever it is: a
  fence opener, a code line, a list item), then `md2gdoc sync` with the block rewrite's guard off. Exit 3; the way: exit
  3 (sync refused: Google refused the requests (<HttpError 400 when requesting
  https://docs.googleapis.com/v1/documents/00000000000000000000000000000000000000000000:batchUpdate?alt=json returned
  "Invalid requests[6].updateParagraphStyle: Index 87 m); the first was {"deleteContentRange": {"range": {"start); 16
  requests in 1 batch; the closing check: not run: Google refused the batch; the gdoc reads as the file after: no.

  What md2gdoc printed:

  ```text
  sync refused: Google refused the requests (<HttpError 400 when requesting https://docs.googleapis.com/v1/documents/00000000000000000000000000000000000000000000:batchUpdate?alt=json returned "Invalid requests[6].updateParagraphStyle: Index 87 m); the first was {"deleteContentRange": {"range": {"startIndex": 1, "endIndex": 78}}}; nothing was written, case.md.gdoc.json is as it was
  ```

  The edit made in the file:

  ````text
  - Para before the block.
  - 
  - ```python
  + Para before the block.```python
  ````

- **second sync**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 3; the way: exit 3 (sync
  refused: Google refused the requests (<HttpError 400 when requesting
  https://docs.googleapis.com/v1/documents/00000000000000000000000000000000000000000000:batchUpdate?alt=json returned
  "Invalid requests[6].updateParagraphStyle: Index 87 m); the first was {"deleteContentRange": {"range": {"start); 16
  requests in 1 batch; the closing check: not run: Google refused the batch; the gdoc reads as the file after: no; 
  quiet:
  NO.

  What md2gdoc printed:

  ```text
  sync refused: Google refused the requests (<HttpError 400 when requesting https://docs.googleapis.com/v1/documents/00000000000000000000000000000000000000000000:batchUpdate?alt=json returned "Invalid requests[6].updateParagraphStyle: Index 87 m); the first was {"deleteContentRange": {"range": {"startIndex": 1, "endIndex": 78}}}; nothing was written, case.md.gdoc.json is as it was
  ```


**B1 CB-024 F22, a code block deleted before a code block** (input from cases.py, CB-024; the two runs agree byte for
byte):

- **rewrite**: the record's file edit F22 of CB-024 (delete a whole fenced block, its fence lines included): the batch
  md2gdoc's push plans for it on the gdoc as read, the block rewrite's guard off, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - 
  - ```py
  - alpha = 1
  - beta = 2
  - ```
  ```

  The gdoc's paragraphs:

  ```text
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  - {foregroundColor}"\ue907""\n"
  + "\n"
  ```


**B1 LI-002 F07, a numbered list rebuilt, two items joined** (input from cases.py, LI-002; the two runs agree byte for
byte):

- **rewrite**: the record's file edit F07 of LI-002 (join a list item line to the next line, which holds text and is no
  fence line): the batch md2gdoc's push plans for it on the gdoc as read, the block rewrite's guard off, one batch.
  Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - 1. Alpha item one  
  - 2. Beta item two  
  - 3. Gamma item three
  + 1. Alpha item one2. Beta item two  
  + 2. Gamma item three
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(DECIMAL) "Alpha item one\n"
  - bullet(DECIMAL) "Beta item two\n"
  - bullet(DECIMAL) "Gamma item three\n"
  + bullet(DECIMAL, {"underline": false}) "Alpha item one2. Beta item two\n"
  + bullet(DECIMAL, {"underline": false}) "Gamma item three\n"
  ```


**B1 EM-521 F01, a word changed in a paragraph of styled words** (input from cases.py, EM-521; the two runs agree byte
for byte):

- **rewrite**: the record's file edit F01 of EM-521 (change a word): the batch md2gdoc's push plans for it on the gdoc
  as read, the block rewrite's guard off, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - An alpha sum 2*3*4 \= 24, spaced \*\* not bold \*\* stars and three \~\~\~tildes\~\~\~ here.
  + An CHANGED sum 2*3*4 \= 24, spaced \*\* not bold \*\* stars and three \~~~tildes~~\~ here.
  ```

  The gdoc's paragraphs:

  ```text
  - "An alpha sum 2"{italic}"3""4 = 24, spaced ** not bold ** stars and three ~~~tildes~~~ here.\n"
  + "An CHANGED sum 2"{italic}"3""4 = 24, spaced ** not bold ** stars and three ~"{strikethrough}"tildes""~ here.\n"
  ```


**B1 AL-001 F29, a new paragraph of marks, links and an emoji** (input from cases.py, AL-001; the two runs agree byte
for byte):

- **rewrite**: the record's file edit F29 of AL-001 (add a paragraph that holds markup: a path with backslashes,
  asterisks between digits, underscores, a link with parentheses, an entity, an emoji, a code span holding a backtick):
  the batch md2gdoc's push plans for it on the gdoc as read, the block rewrite's guard off, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + 
  + ADDEDLINE C:\\dir\\file 2*3*4 snake\_case\_name [p](https://example.com/a\(b\)c) & 😀 ``a`b``
  ```

  The gdoc's paragraphs:

  ```text
  + "\n"
  + "ADDEDLINE C:\\dir\\file 2"{italic}"3""4 snake_case_name "{foregroundColor,link,underline}"p"" & \ud83d\ude00 
      "{Roboto Mono}"a`b\n"
  ```


**B1 LK-001 F03, a line added after a link line, a link in the new words** (input from cases.py, LK-001; the two runs
agree byte for byte):

- **rewrite**: the record's file edit F03 of LK-001 (add a line after a link line): the batch md2gdoc's push plans for
  it on the gdoc as read, the block rewrite's guard off, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - A line with [alpha link](https://example.com/page-one) in it.
  + A line with [alpha](https://example.com/page-one) [link](https://example.com/page-one) in it. ADDEDLINE [more](https://example.com/more)
  ```

  The gdoc's paragraphs:

  ```text
  - "A line with "{foregroundColor,link,underline}"alpha link"" in it.\n"
  + "A line with "{foregroundColor,link,underline}"alpha"" "{foregroundColor,link,underline}"link"" in it. ADDEDLINE 
      "{foregroundColor,link,underline}"more""\n"
  ```


**B1 CB-001 F21, a new code block at the end, U+E907 put in** (input from cases.py, CB-001; the two runs agree byte for
byte):

- **rewrite**: the record's file edit F21 of CB-001 (a new fenced block with a language at the end of the content): the
  batch md2gdoc's push plans for it on the gdoc as read, the block rewrite's guard off, one batch. Refused: HTTP 400,
  `Invalid requests[3].updateParagraphStyle: Index 96 must be less than the end index of the referenced segment, 96.`
  The model refuses the batch, as Google did.
  The export and the gdoc's paragraphs are as before.

**B1 HD-001 F32, a heading's level changed** (input from cases.py, HD-001; the two runs agree byte for byte):

- **rewrite**: the record's file edit F32 of HD-001 (a heading's level changed: one more number sign): the batch
  md2gdoc's push plans for it on the gdoc as read, the block rewrite's guard off, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - ## **Alpha heading here**
  + ### **Alpha heading here**
  ```

  The gdoc's paragraphs:

  ```text
  - HEADING_2 "Alpha heading here\n"
  + HEADING_3 "Alpha heading here\n"
  ```


**B1 HD-005 F03, a heading added after a bold heading** (input from cases.py, HD-005; the two runs agree byte for byte):

- **rewrite**: the record's file edit F03 of HD-005 (add a line after a heading line): the batch md2gdoc's push plans
  for it on the gdoc as read, the block rewrite's guard off, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + ## **ADDEDLINE heading**
  + 
  ```

  The gdoc's paragraphs:

  ```text
  - HEADING_2 {bold}"Alpha heading here""\n"
  + HEADING_2 {bold}"Alpha heading here\n"
  + HEADING_2 "ADDEDLINE heading\n"
  ```


**B1 LI-001 F37, two items of a `-` list swapped, the list rebuilt** (input from cases.py, LI-001; the two runs agree
byte for byte):

- **rewrite**: the record's file edit F37 of LI-001 (a list item line and the line after it change places): the batch
  md2gdoc's push plans for it on the gdoc as read, the block rewrite's guard off, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + - Beta item two  
  - - Beta item two  
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  - bullet(-) "Beta item two\n"
  - bullet(-) "Gamma item three\n"
  + bullet(➔, {"underline": false}) "Beta item two\n"
  + bullet(➔, {"underline": false}) "Alpha item one\n"
  + bullet(➔, {"underline": false}) "Gamma item three\n"
  ```


**B1 CB-028 F03, a line added inside an indented code block** (input from cases.py, CB-028; the two runs agree byte for
byte):

- **rewrite**: the record's file edit F03 of CB-028 (add a line after a code line): the batch md2gdoc's push plans for
  it on the gdoc as read, the block rewrite's guard off, one batch. Applied.
  The model gives the same gdoc (its paragraphs, styles and lists) and another export.

  The export:

  ```text
  - ```
  - \`\`\`python
  - alpha = 1
  - beta = 2
  - gamma = 3
  - \`\`\`
  - ```
  + \\`` `\`\`python ``  
  + a`lpha = 1`  
  + A`DDEDLINE = 9`  
  + b`eta = 2`  
  + g`amma = 3`  
  + \\`` `\`\` ``
  ```

  The gdoc's paragraphs:

  ```text
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"\\`\\`\\`python\n"
  - {fontSize,foregroundColor,Roboto Mono}"alpha = 1\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = 2\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = 3\n"
  - {fontSize,foregroundColor,Roboto Mono}"\\`\\`\\`\n"
  - {foregroundColor}"\ue907""\n"
  + "\\"{Roboto Mono}"`\\`\\`python\n"
  + "a"{Roboto Mono}"lpha = 1\n"
  + "A"{Roboto Mono}"DDEDLINE = 9\n"
  + "b"{Roboto Mono}"eta = 2\n"
  + "g"{Roboto Mono}"amma = 3\n"
  + "\\"{Roboto Mono}"`\\`\\`\n"
  + "\n"
  ```


**B1 PA-001, a hard break in a paragraph** (input from cases.py, PA-001; the two runs agree byte for byte):

- **break**: `insertText` of `\u000bsecond line` at the end of `Para before the block.`'s words, the recipe a hard break
  in a paragraph would need, which the block rewrite refuses today. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the block.  
  + second line
  ```

  The gdoc's paragraphs:

  ```text
  - "Para before the block.\n"
  + "Para before the block.\u000bsecond line\n"
  ```


## B2: the resets and the off styles

Asked: Whether RESET_PARAGRAPH and RESET_TEXT, fields with no value, and the "off" text styles change anything on words
that hold none of them; the paragraph reset after deleteParagraphBullets: does that request leave indent?

Measured: 2 measurements, each on two gdocs; the two runs agree in all 2. The file is [item-B2.json](item-B2.json).

Gathered from the file:

- B2 the resets and the off styles on a heading, a list and styled words, run A: `paragraph reset` changed:
  `Beta item one`: indentFirstLine 18 PT to none, indentStart 36 PT to none, spacingMode "COLLAPSE_LISTS" to none;
  `Beta item two`: indentFirstLine 18 PT to none, indentStart 36 PT to none, spacingMode "COLLAPSE_LISTS" to none;
  ``: indentFirstLine 0 PT to none, indentStart 0 PT to none, spaceAbove 0 PT to none, spaceBelow 0 PT to none; ``:
  indentFirstLine 0 PT to none, indentStart 0 PT to none, spaceAbove 0 PT to none, spaceBelow 0 PT to none; `text reset`
  changed: `Beta item one`: the bullet's text style {} to {"underline":false}; `Beta item two`: the bullet's text style
  {} to {"underline":false}; `off styles` changed: no paragraph style, bullet or text style of any paragraph changed.
- B2 deleteParagraphBullets, then the paragraph reset, on a nested list, LI-003, run A: `no bullets` changed:
  `Alpha item one`: indentFirstLine 18 PT to none, indentStart 36 PT to none, spacingMode "COLLAPSE_LISTS" to none,
  bullet level 0 to none; `Beta item two`: indentFirstLine 54 PT to 36 PT, indentStart 72 PT to 36 PT, spacingMode
  "COLLAPSE_LISTS" to none, bullet level 1 to none; `Gamma item three`: indentFirstLine 90 PT to 72 PT, indentStart 108
  PT to 72 PT, spacingMode "COLLAPSE_LISTS" to none, bullet level 2 to none; `Delta item four`: indentFirstLine 18 PT to
  none, indentStart 36 PT to none, spacingMode "COLLAPSE_LISTS" to none, bullet level 0 to none; `paragraph reset`
  changed: `Beta item two`: indentFirstLine 36 PT to none, indentStart 36 PT to none; `Gamma item three`:
  indentFirstLine 72 PT to none, indentStart 72 PT to none.

**B2 the resets and the off styles on a heading, a list and styled words** (input from live.py: a heading, a `*` list of
two items and a paragraph of bold and italic words between the two paragraphs every case has; the two runs agree byte
for byte):

- **paragraph reset**: `updateParagraphStyle` with an empty paragraph style and the fields alignment, direction,
  indentEnd, indentFirstLine, indentStart, lineSpacing, spaceAbove, spaceBelow, spacingMode, the block rewrite's
  RESET_PARAGRAPH, from index 1 to the body's last newline. Applied.
  The model gives the same gdoc and the same export.
  The export and the gdoc's paragraphs are as before.
- **text reset**: `updateTextStyle` with an empty text style and the fields backgroundColor, baselineOffset, fontSize,
  foregroundColor, smallCaps, underline, the block rewrite's RESET_TEXT, from index 1 to the body's last newline.
  Applied.
  The model gives the same gdoc and the same export.
  The export is as before, byte for byte.

  The gdoc's paragraphs:

  ```text
  - bullet(●) "Beta item one\n"
  - bullet(●) "Beta item two\n"
  + bullet(●, {"underline": false}) "Beta item one\n"
  + bullet(●, {"underline": false}) "Beta item two\n"
  ```

- **off styles**: the block rewrite's "off" styles, `bold`, `italic` and `strikethrough` false, `weightedFontFamily` and
  `link` cleared, each one `updateTextStyle`, over `Para before the block.`, the heading (all but bold, as the rewrite
  sends them) and each item, words that hold none of them. Applied.
  The model gives the same gdoc and the same export.
  The export and the gdoc's paragraphs are as before.

**B2 deleteParagraphBullets, then the paragraph reset, on a nested list, LI-003** (input from cases.py, LI-003; the two
runs agree byte for byte):

- **no bullets**: `deleteParagraphBullets` over the four items, from `Alpha item one`'s start to `Delta item four`'s
  newline. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - Alpha item one  
  -   - Beta item two  
  -     - Gamma item three  
  - - Delta item four
  + Alpha item one  
  + Beta item two  
  + Gamma item three  
  + Delta item four
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  - bullet(-) "Beta item two\n"
  - bullet(-) "Gamma item three\n"
  - bullet(-) "Delta item four\n"
  + "Alpha item one\n"
  + "Beta item two\n"
  + "Gamma item three\n"
  + "Delta item four\n"
  ```

- **paragraph reset**: the block rewrite's RESET_PARAGRAPH over the same four paragraphs. Applied.
  The model gives the same gdoc and the same export.
  The export and the gdoc's paragraphs are as before.

## B3: a heading's bold

Asked: A heading's bold: updateTextStyle with fields bold and an empty text style on a heading; text made a heading
where a bold run was.

Measured: 2 measurements, each on two gdocs; the two runs agree in all 2. The file is [item-B3.json](item-B3.json).

Gathered from the file:

- B3 a paragraph opening with bold words made a heading by the block rewrite, run A: md2gdoc reads the export after the
  last step as the file the edit gives: yes.
- B3 a heading's bold cleared, HD-001, run A: `bold cleared` changed: no paragraph style, bullet or text style of any
  paragraph changed.
- B3 a paragraph opening with bold words made a heading by the block rewrite, run A: `rewrite`: md2gdoc's closing check
  passed; `rewrite` changed: the paragraphs' text changed: `Para before the block.`, ``, `Alpha heading words.`, ``,
  `Para after the block.`.

**B3 a heading's bold cleared, HD-001** (input from cases.py, HD-001; the two runs agree byte for byte):

- **bold cleared**: `updateTextStyle` with an empty text style and the field `bold` over the heading's words
  `Alpha heading here`. Applied.
  The model gives the same gdoc and the same export.
  The export and the gdoc's paragraphs are as before.

**B3 a paragraph opening with bold words made a heading by the block rewrite** (input from live.py: a paragraph opening
with bold words between the two paragraphs every case has; the two runs agree byte for byte):

- **rewrite**: `**Alpha bold** words one.` made `## Alpha heading words.` in the file: the batch md2gdoc's block rewrite
  plans for it, made to rewrite the block, its guard off. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - **Alpha bold** words one.
  + ## **Alpha heading words.**
  ```

  The gdoc's paragraphs:

  ```text
  - {bold}"Alpha bold"" words one.\n"
  + HEADING_2 "Alpha heading words.\n"
  ```


## B4: ranges ending at the body's last index

Asked: Style and bullet ranges ending at the body's last index: a block last in a gdoc with no footer.

Measured: 1 measurement, each on two gdocs; the two runs agree in all 1. The file is [item-B4.json](item-B4.json).

Gathered from the file:

- B4 the last paragraph made a `*` item by the block rewrite, PA-001, run A: md2gdoc reads the export after the last
  step as the file the edit gives: yes.
- B4 the last paragraph made a `*` item by the block rewrite, PA-001, run A: `rewrite`: md2gdoc's closing check passed.

**B4 the last paragraph made a `*` item by the block rewrite, PA-001** (input from cases.py, PA-001; the two runs agree
byte for byte):

- **rewrite**: `Para after the block.`, last in the gdoc, which has no footer, made `* Para after the block.` in the
  file: the batch md2gdoc's block rewrite plans, made to rewrite the block, its ranges ending at the body's last index.
  Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para after the block.
  + * Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  - "Para after the block.\n"
  + bullet(●, {"underline": false}) "Para after the block.\n"
  ```


## B5: nesting by leading tabs

Asked: Several leading tabs, and paragraphs at different depths in one createParagraphBullets (W3 measured one tab on
one paragraph).

Measured: 2 measurements, each on two gdocs; the two runs agree in all 2. The file is [item-B5.json](item-B5.json).

Gathered from the file:

- B5 four new items at depths 0, 1, 2 and 1 by leading tabs, PA-001, run A: `nest`, the items after: `Delta one` LIST_1
  level 0, `Delta two` LIST_1 level 1, `Delta three` LIST_1 level 2, `Delta four` LIST_1 level 1.
- B5 one new item behind two tabs, PA-001, run A: `two tabs`, the items after: `Delta deep` LIST_1 level 0.

**B5 four new items at depths 0, 1, 2 and 1 by leading tabs, PA-001** (input from cases.py, PA-001; the two runs agree
byte for byte):

- **nest**: one batch: `insertText` of `\n\nDelta one\n\tDelta two\n\t\tDelta three\n\tDelta four` at the end of
  `Para after the block.`, then `createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE from `Delta one`'s start to the
  body's end. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + 
  + * Delta one  
  +   * Delta two  
  +     * Delta three  
  +   * Delta four
  ```

  The gdoc's paragraphs:

  ```text
  + "\n"
  + bullet(●, {"underline": false}) "Delta one\n"
  + bullet(○, {"underline": false}) "Delta two\n"
  + bullet(■, {"underline": false}) "Delta three\n"
  + bullet(○, {"underline": false}) "Delta four\n"
  ```


**B5 one new item behind two tabs, PA-001** (input from cases.py, PA-001; the two runs agree byte for byte):

- **two tabs**: one batch: `insertText` of `\n\n\t\tDelta deep` at the end of `Para after the block.`, then
  `createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE over it to the body's end. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + 
  + * Delta deep
  ```

  The gdoc's paragraphs:

  ```text
  + "\n"
  + bullet(●, {"underline": false}) "Delta deep\n"
  ```


## B7: a footer after a code block, imported

Asked: One import of an md with a footer after a code block, for the 27 md edits that miss the goal only with a footer.

Measured: 1 measurement, each on two gdocs; the two runs agree in all 1. The file is [item-B7.json](item-B7.json).

Gathered from the file:

- B7 a footer after a code block, imported, run A: the footer's label is a paragraph of its own.

**B7 a footer after a code block, imported** (input from live.py: a paragraph, a code block last, then the footer as
md2gdoc's `with_footer` writes it, its link FT-562's; the two runs agree byte for byte):

- The import: the model's import gives another gdoc and another export.

  The export:

  ````text
  Para before the block.
  
  ```py
  alpha = 1
  beta = 2
  ```
  
  Read-only Footer For Sync
  
  * md2gdoc sync last change: 0000-00-00 00:00am ZZZ  
  * `notes/file.md`  
  * [https\://docs.google.com/document/d/0000/edit](https://docs.google.com/document/d/0000/edit)
  ````

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  {foregroundColor}"\ue907""\n"
  "Read-only Footer For Sync\n"
  "\n"
  bullet(●) "md2gdoc sync last change: 0000-00-00 00:00am ZZZ\n"
  bullet(●) {foregroundColor,Roboto Mono}"notes/file.md""\n"
  bullet(●) {foregroundColor,link,underline}"https://docs.google.com/document/d/0000/edit""\n"
  ```


## B8: each rewritten block's md imported by Google

Asked: Each md B1 edits to, imported by Google, to compare with the block rewrite's gdoc (PD-006's option 4).

Measured: 14 measurements, each on one gdoc, as the list asks. The file is [item-B8.json](item-B8.json).

Gathered from the file:

- B8 CB-023 F22, imported, run A: Google's import gives the gdoc and the export the block rewrite gave.
- B8 AL-001 F31, imported, run A: Google's import gives the same gdoc and another export.
- B8 CB-001 F41, imported, run A: Google's import gives the gdoc and the export the block rewrite gave.
- B8 CB-001 F15, imported, run A: Google refused the block rewrite's batch, so there is no rewrite to compare.
- B8 CB-024 F22, imported, run A: Google's import gives another gdoc than the block rewrite, from paragraph 2 (4
  paragraphs, the rewrite's 5) and the same export.
- B8 LI-002 F07, imported, run A: Google's import gives the gdoc and the export the block rewrite gave.
- B8 EM-521 F01, imported, run A: Google's import gives another gdoc than the block rewrite, from paragraph 3 (5
  paragraphs, the rewrite's 5) and another export.
- B8 AL-001 F29, imported, run A: Google's import gives the gdoc and the export the block rewrite gave.
- B8 LK-001 F03, imported, run A: Google's import gives another gdoc than the block rewrite, from paragraph 3 (5
  paragraphs, the rewrite's 5) and another export.
- B8 CB-001 F21, imported, run A: Google refused the block rewrite's batch, so there is no rewrite to compare.
- B8 HD-001 F32, imported, run A: Google's import gives the gdoc and the export the block rewrite gave.
- B8 HD-005 F03, imported, run A: Google's import gives the gdoc and the export the block rewrite gave.
- B8 LI-001 F37, imported, run A: Google's import gives the gdoc and the export the block rewrite gave.
- B8 CB-028 F03, imported, run A: Google's import gives another gdoc than the block rewrite, from paragraph 3 (10
  paragraphs, the rewrite's 10) and another export.

**B8 CB-023 F22, imported** (input from the file B1's measurement
`B1 CB-023 F22, a run of paragraphs: a code block with no blank lines around it deleted` edits to, imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block. Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block. Para after the block.\n"
  ```


**B8 AL-001 F31, imported** (input from the file B1's measurement
`B1 AL-001 F31, a paragraph made a `-` item, a flat list` edits to, imported; one run):

- The import: the model's import gives the same gdoc and another export.

  The export:

  ```text
  - Para before the block.
  
  >   
  > \[\!NOTE\] Alpha note here.
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  bullet(-) "Para before the block.\n"
  "\n"
  "[!NOTE] Alpha note here.\n"
  "\n"
  "Para after the block.\n"
  ```


**B8 CB-001 F41, imported** (input from the file B1's measurement
`B1 CB-001 F41, everything deleted, the emptied unit made a plain paragraph` edits to, imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  
  ```

  The gdoc's paragraphs:

  ```text
  "\n"
  ```


**B8 CB-001 F15, imported** (input from the file B1's measurement
`B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten, U+E907 put in` edits to, imported;
one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ````text
  Para before the block.\`\`\`python alpha \= 1 beta \= 2 gamma \= 3
  
  ```
  
  Para after the block.
  ```
  
  
  ````

  The gdoc's paragraphs:

  ````text
  "Para before the block.```python alpha = 1 beta = 2 gamma = 3\n"
  "\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"\n"
  {fontSize,foregroundColor,Roboto Mono}"Para after the block.\n"
  {foregroundColor}"\ue907""\n"
  ````


**B8 CB-024 F22, imported** (input from the file B1's measurement
`B1 CB-024 F22, a code block deleted before a code block` edits to, imported; one run):

- The import: the model's import gives the same gdoc and another export.

  The export:

  ````text
  
  
  ```
  gamma = 3
  delta = 4
  ```
  
  
  ````

  The gdoc's paragraphs:

  ```text
  "\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"gamma = 3\n"
  {fontSize,foregroundColor,Roboto Mono}"delta = 4\n"
  {foregroundColor}"\ue907""\n"
  ```


**B8 LI-002 F07, imported** (input from the file B1's measurement
`B1 LI-002 F07, a numbered list rebuilt, two items joined` edits to, imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block.
  
  1. Alpha item one2. Beta item two  
  2. Gamma item three
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  bullet(DECIMAL) "Alpha item one2. Beta item two\n"
  bullet(DECIMAL) "Gamma item three\n"
  "\n"
  "Para after the block.\n"
  ```


**B8 EM-521 F01, imported** (input from the file B1's measurement
`B1 EM-521 F01, a word changed in a paragraph of styled words` edits to, imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block.
  
  An CHANGED sum 2*3*4 \= 24, spaced \*\* not bold \*\* stars and three \~\~\~tildes\~\~\~ here.
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  "An CHANGED sum 2"{italic}"3""4 = 24, spaced ** not bold ** stars and three ~~~tildes~~~ here.\n"
  "\n"
  "Para after the block.\n"
  ```


**B8 AL-001 F29, imported** (input from the file B1's measurement
`B1 AL-001 F29, a new paragraph of marks, links and an emoji` edits to, imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block.
  
  ADDEDLINE C:\\dir\\file 2*3*4 snake\_case\_name [p](https://example.com/a\(b\)c) & 😀 ``a`b``
  
  > \[\!NOTE\] Alpha note here.
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  "ADDEDLINE C:\\dir\\file 2"{italic}"3""4 snake_case_name "{foregroundColor,link,underline}"p"" & \ud83d\ude00 
      "{foregroundColor,Roboto Mono}"a`b""\n"
  "\n"
  "[!NOTE] Alpha note here.\n"
  "\n"
  "Para after the block.\n"
  ```


**B8 LK-001 F03, imported** (input from the file B1's measurement
`B1 LK-001 F03, a line added after a link line, a link in the new words` edits to, imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block.
  
  A line with [alpha link](https://example.com/page-one) in it. ADDEDLINE [more](https://example.com/more)
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  "A line with "{foregroundColor,link,underline}"alpha link"" in it. ADDEDLINE 
      "{foregroundColor,link,underline}"more""\n"
  "\n"
  "Para after the block.\n"
  ```


**B8 CB-001 F21, imported** (input from the file B1's measurement
`B1 CB-001 F21, a new code block at the end, U+E907 put in` edits to, imported; one run):

- The import: the model's import gives the same gdoc and another export.

  The export:

  ````text
  Para before the block.
  
  ```py
  alpha = 1
  beta = 2
  gamma = 3
  ```
  
  Para after the block.
  
  ```
  ADDEDBLOCK = 9
  ```
  
  
  ````

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  {foregroundColor}"\ue907""\n"
  "Para after the block.\n"
  "\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"ADDEDBLOCK = 9\n"
  {foregroundColor}"\ue907""\n"
  ```


**B8 HD-001 F32, imported** (input from the file B1's measurement `B1 HD-001 F32, a heading's level changed` edits to,
imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block.
  
  ### **Alpha heading here**
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  HEADING_3 "Alpha heading here\n"
  "Para after the block.\n"
  ```


**B8 HD-005 F03, imported** (input from the file B1's measurement `B1 HD-005 F03, a heading added after a bold heading`
edits to, imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block.
  
  ## **Alpha heading here**
  
  ## **ADDEDLINE heading**
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  HEADING_2 {bold}"Alpha heading here""\n"
  HEADING_2 "ADDEDLINE heading\n"
  "Para after the block.\n"
  ```


**B8 LI-001 F37, imported** (input from the file B1's measurement
`B1 LI-001 F37, two items of a `-` list swapped, the list rebuilt` edits to, imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block.
  
  - Beta item two  
  - Alpha item one  
  - Gamma item three
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  bullet(-) "Beta item two\n"
  bullet(-) "Alpha item one\n"
  bullet(-) "Gamma item three\n"
  "\n"
  "Para after the block.\n"
  ```


**B8 CB-028 F03, imported** (input from the file B1's measurement
`B1 CB-028 F03, a line added inside an indented code block` edits to, imported; one run):

- The import: the model's import makes no gdoc of the file.

  The export:

  ````text
  Para before the block.
  
  ```
  \`\`\`python
  alpha = 1
  ADDEDLINE = 9
  beta = 2
  gamma = 3
  \`\`\`
  ```
  
  Para after the block.
  ````

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"\\`\\`\\`python\n"
  {fontSize,foregroundColor,Roboto Mono}"alpha = 1\n"
  {fontSize,foregroundColor,Roboto Mono}"ADDEDLINE = 9\n"
  {fontSize,foregroundColor,Roboto Mono}"beta = 2\n"
  {fontSize,foregroundColor,Roboto Mono}"gamma = 3\n"
  {fontSize,foregroundColor,Roboto Mono}"\\`\\`\\`\n"
  {foregroundColor}"\ue907""\n"
  "Para after the block.\n"
  ```


## E1: the refused md edits' batches, as md2gdoc plans them

Asked: The request shapes md2gdoc has not seen Google apply, for the recorded md edits it refuses for them alone: the
fewest of those edits that hold the shapes of the most, chosen by
[live6_select.py](../../../chadkit/work/PT-066/live6_select.py), each sent as the batch md2gdoc plans for it, the guard
of the block rewrite off, several one after another in one gdoc, whose file is one case or several joined.

Measured: 10 measurements, each on two gdocs; the two runs agree in all 10. The file is [item-E1.json](item-E1.json).

Gathered from the file:

- E1 gdoc 1, CB-001, LK-559, CS-503, CB-013, FT-001, CB-012, HD-001, HD-002, run A: `LK-559 F01, block rewrite`: the
  model gives the same gdoc and the same export; md2gdoc's closing check passed. `CS-503 F01, block rewrite`: the model
  gives the same gdoc and the same export; md2gdoc's closing check passed. `CB-001 F12, in place`: the model refuses the
  batch, as Google did. `CB-013 F03, in place`: the model gives the same gdoc and the same export; md2gdoc's closing
  check passed. `FT-001 F37, block rewrite`: the model gives the same gdoc and the same export; md2gdoc's closing check
  passed. `CB-012 F05, in place`: the model gives the same gdoc and the same export; md2gdoc's closing check passed.
  `HD-001 F03, block rewrite`: the model gives the same gdoc and the same export; md2gdoc's closing check passed.
  `HD-002 F05, block rewrite`: the model gives the same gdoc and the same export; md2gdoc's closing check passed.
- E1 gdoc 2, CB-025, run A: `CB-025 F15, block rewrite`: the model gives the same gdoc and the same export; md2gdoc's
  closing check passed.
- E1 gdoc 3, CB-507, run A: `CB-507 F03, in place`: the model gives the same gdoc and the same export; md2gdoc's closing
  check passed.
- E1 gdoc 4, FT-001, CB-288, CB-011, ST-003, TL-001, HD-515, CB-231, CB-024, run A: `CB-288 F03, in place`: the model
  gives the same gdoc and the same export; md2gdoc's closing check passed. `CB-011 F05, in place`: the model gives the
  same gdoc and the same export; md2gdoc's closing check passed. `ST-003 F03, block rewrite`: the model gives the same
  gdoc and the same export; md2gdoc's closing check passed. `FT-001 F15, block rewrite`: the model gives the same gdoc
  and the same export; md2gdoc's closing check passed. `CB-024 F09, block rewrite`: the model gives the same gdoc and
  the same export; md2gdoc's closing check passed. `TL-001 F24, in place`: the model gives the same gdoc and the same
  export; md2gdoc's closing check passed. `HD-515 F15, block rewrite`: the model gives the same gdoc and the same
  export; md2gdoc's closing check passed. `CB-231 F03, in place`: the model gives the same gdoc and the same export;
  md2gdoc's closing check passed.
- E1 gdoc 5, CB-007, run A: `CB-007 F15, block rewrite`: the model gives the same gdoc and the same export; md2gdoc's
  closing check passed.
- E1 gdoc 6, CB-018, run A: `CB-018 F15, block rewrite`: the model gives the same gdoc and the same export; md2gdoc's
  closing check passed.
- E1 gdoc 7, CB-024, run A: `CB-024 F41, block rewrite`: the model gives the same gdoc and the same export; md2gdoc's
  closing check passed.
- E1 gdoc 8, TB-001, HD-001, HD-003, MA-001, CB-304, TL-001, LI-002, HD-539, run A: `TB-001 F12, block rewrite`: the
  model gives the same gdoc and the same export; md2gdoc's closing check passed. `HD-001 F32, block rewrite`: the model
  gives the same gdoc and the same export; md2gdoc's closing check passed. `HD-003 F03, block rewrite`: the model gives
  the same gdoc and the same export; md2gdoc's closing check passed. `MA-001 F03, block rewrite`: the model gives the
  same gdoc and the same export; md2gdoc's closing check passed. `CB-304 F03, in place`: the model gives the same gdoc
  and the same export; md2gdoc's closing check passed. `TL-001 F07, block rewrite`: the model gives the same gdoc and
  the same export; md2gdoc's closing check passed. `LI-002 F07, block rewrite`: the model gives the same gdoc and the
  same export; md2gdoc's closing check passed. `HD-539 F03, block rewrite`: the model gives the same gdoc and the same
  export; md2gdoc's closing check passed.
- E1 gdoc 9, CB-001, HD-001, CB-305, CB-391, CB-030, run A: `CB-001 F12, block rewrite`: the model gives the same gdoc
  and the same export; md2gdoc's closing check passed. `HD-001 F06, block rewrite`: the model gives the same gdoc and
  the same export; md2gdoc's closing check passed. `CB-030 F22, block rewrite`: the model gives the same gdoc and the
  same export; md2gdoc's closing check passed. `CB-305 F03, in place`: the model gives the same gdoc and the same
  export; md2gdoc's closing check passed. `CB-391 F22, block rewrite`: the model gives the same gdoc and the same
  export; md2gdoc's closing check passed.
- E1 gdoc 10, CB-031, HD-560, run A: `CB-031 F12, in place`: the model gives the same gdoc and the same export;
  md2gdoc's closing check passed. `HD-560 F03, block rewrite`: the model gives the same gdoc and the same export;
  md2gdoc's closing check passed.

**E1 gdoc 1, CB-001, LK-559, CS-503, CB-013, FT-001, CB-012, HD-001, HD-002** (input from cases.py, CB-001, LK-559,
CS-503, CB-013, FT-001, CB-012, HD-001, HD-002, joined by a blank line each; the two runs agree byte for byte):

- **LK-559 F01, block rewrite**: the record's file edit F01 of LK-559 (change a word): the batch md2gdoc's push plans
  for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - A line with [alpha ref](https://example.com/page-one) and [beta ref](https://example.com/page-two) in it.
  + A line with [CHANGED ref](https://example.com/page-one) and [beta ref](https://example.com/page-two) in it.
  ```

  The gdoc's paragraphs:

  ```text
  - "A line with "{foregroundColor,link,underline}"alpha ref"" and "{foregroundColor,link,underline}"beta ref"" in 
      it.\n"
  + "A line with "{foregroundColor,link,underline}"CHANGED ref"" and "{foregroundColor,link,underline}"beta ref"" in 
      it.\n"
  ```

- **CS-503 F01, block rewrite**: the record's file edit F01 of CS-503 (change a word): the batch md2gdoc's push plans
  for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - `alpha = 1`  
  + `CHANGED = 1`  
  ```

  The gdoc's paragraphs:

  ```text
  - {foregroundColor,Roboto Mono}"alpha = 1""\u000b"{foregroundColor,Roboto Mono}"beta = 
      2""\u000b"{foregroundColor,Roboto Mono}"gamma = 3""\n"
  + {Roboto Mono}"CHANGED = 1""\u000b"{Roboto Mono}"beta = 2""\u000b"{Roboto Mono}"gamma = 3\n"
  ```

- **CB-001 F12, in place**: the record's file edit F12 of CB-001 (delete a prose line): the batch in place md2gdoc's
  plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Refused: HTTP 400,
  `Invalid requests[0].deleteContentRange: Invalid deletion range. Cannot delete the requested range.`
  The model refuses the batch, as Google did.
  The export and the gdoc's paragraphs are as before.
- **CB-013 F03, in place**: the record's file edit F03 of CB-013 (add a line after a code line): the batch in place
  md2gdoc's plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + ADDEDLINE = 9
  ```

  The gdoc's paragraphs:

  ```text
  + {fontSize,foregroundColor,Roboto Mono}"ADDEDLINE = 9\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  + {fontSize,foregroundColor,Roboto Mono}"beta = 2\n"
  ```

- **FT-001 F37, block rewrite**: the record's file edit F37 of FT-001 (a list item line and the line after it change
  places): the batch md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch.
  Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - Alpha item one  
  - - Gamma item three
  + - Gamma item three  
  + - Alpha item one
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  - bullet(-) "Gamma item three\n"
  + bullet(➔, {"underline": false}) "Gamma item three\n"
  + bullet(➔, {"underline": false}) "Alpha item one\n"
  ```

- **CB-012 F05, in place**: the record's file edit F05 of CB-012 (delete a code line): the batch in place md2gdoc's
  plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - alpha = 1
  ```

  The gdoc's paragraphs:

  ```text
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  - {fontSize,foregroundColor,Roboto Mono}"\t"{fontSize,foregroundColor,Roboto Mono}"beta = 
      "{fontSize,foregroundColor,Roboto Mono}"2\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma\t= "{fontSize,foregroundColor,Roboto Mono}"3\n"
  - {fontSize,foregroundColor,Roboto Mono}"delta = "{fontSize,foregroundColor,Roboto Mono}"4\n"
  + {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"\tbeta = 2"{fontSize,foregroundColor,Roboto 
      Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"gamma\t= 3\n"
  + {fontSize,foregroundColor,Roboto Mono}"delta = 4"{fontSize,foregroundColor,Roboto Mono}"\n"
  ```

- **HD-001 F03, block rewrite**: the record's file edit F03 of HD-001 (add a line after a heading line): the batch
  md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + ## **ADDEDLINE heading**
  + 
  ```

  The gdoc's paragraphs:

  ```text
  + HEADING_2 "ADDEDLINE heading\n"
  ```

- **HD-002 F05, block rewrite**: the record's file edit F05 of HD-002 (delete a heading line): the batch md2gdoc's push
  plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - # **Alpha heading here**
  + \==================
  ```

  The gdoc's paragraphs:

  ```text
  - HEADING_1 "Alpha heading here\n"
  + "\n"
  + "==================\n"
  + "\n"
  ```


**E1 gdoc 2, CB-025** (input from cases.py, CB-025; the two runs agree byte for byte):

- **CB-025 F15, block rewrite**: the record's file edit F15 of CB-025 (join a prose line to the next line that holds
  text, whatever it is: a fence opener, a code line, a list item): the batch md2gdoc's push plans for it, the block
  rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the block.\`\`\`python title="example.py" {1,3} alpha \= 1 beta \= 2 gamma \= 3
  - ```
  - alpha = 1
  - beta = 2
  - gamma = 3
  + ```
  + 
  + 
  ```

  The gdoc's paragraphs:

  ```text
  - "Para before the block.\n"
  + "Para before the block.```python title=\"example.py\" {1,3} alpha = 1 beta = 2 gamma = 3\n"
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = 1\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = 2\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = 3\n"
  + {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"Para after the block.\n"
  - "Para after the block.\n"
  + "\n"
  ```


**E1 gdoc 3, CB-507** (input from cases.py, CB-507; the two runs agree byte for byte):

- **CB-507 F03, in place**: the record's file edit F03 of CB-507 (add a line after a code line): the batch in place
  md2gdoc's plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + ADDEDLINE = 9
  ```

  The gdoc's paragraphs:

  ```text
  + {fontSize,foregroundColor,Roboto Mono}"ADDEDLINE = 9\n"
  - {fontSize,foregroundColor,Roboto Mono}"[https://example.com/x](https://example.com/x)\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3  \n"
  + {fontSize,foregroundColor,Roboto Mono}"[https://example.com/x](https://example.com/x)"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"gamma = 3  \n"
  ```


**E1 gdoc 4, FT-001, CB-288, CB-011, ST-003, TL-001, HD-515, CB-231, CB-024** (input from cases.py, FT-001, CB-288,
CB-011, ST-003, TL-001, HD-515, CB-231, CB-024, joined by a blank line each; the two runs agree byte for byte):

- **CB-288 F03, in place**: the record's file edit F03 of CB-288 (add a line after a code line): the batch in place
  md2gdoc's plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + ADDEDLINE = 9
  ```

  The gdoc's paragraphs:

  ```text
  - {fontSize,foregroundColor,Roboto Mono}"<script>alert("{fontSize,foregroundColor,Roboto 
      Mono}"1"{fontSize,foregroundColor,Roboto Mono}")</script>\n"
  - {fontSize,foregroundColor,Roboto Mono}"<style>p{}</style>\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  + {fontSize,foregroundColor,Roboto Mono}"ADDEDLINE = 9\n"
  + {fontSize,foregroundColor,Roboto Mono}"<script>alert(1)</script>\n"
  + {fontSize,foregroundColor,Roboto Mono}"<style>p{}</style>"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"gamma = 3\n"
  ```

- **CB-011 F05, in place**: the record's file edit F05 of CB-011 (delete a code line): the batch in place md2gdoc's
  plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - alpha = 1
  ```

  The gdoc's paragraphs:

  ```text
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2  \n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3 \n"
  - {fontSize,foregroundColor,Roboto Mono}"delta = "{fontSize,foregroundColor,Roboto Mono}"4\n"
  + {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"beta = 2  "{fontSize,foregroundColor,Roboto 
      Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"gamma = 3"{fontSize,foregroundColor,Roboto Mono}" \n"
  + {fontSize,foregroundColor,Roboto Mono}"delta = 4"{fontSize,foregroundColor,Roboto Mono}"\n"
  ```

- **ST-003 F03, block rewrite**: the record's file edit F03 of ST-003 (add a line after a strikethrough line): the batch
  md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - A line with ~~alpha **bold** struck~~ and **bold ~~struck~~ bold** words.
  + A line with ~~alpha **bold** struck~~ and **bold ~~struck~~ bold** words. ADDEDLINE ~~more~~
  ```

  The gdoc's paragraphs:

  ```text
  - "A line with "{strikethrough}"alpha "{bold,strikethrough}"bold"{strikethrough}" struck"" and "{bold}"bold 
      "{bold,strikethrough}"struck"{bold}" bold"" words.\n"
  + "A line with "{strikethrough}"alpha "{bold,strikethrough}"bold"{strikethrough}" struck"" and "{bold}"bold 
      "{bold,strikethrough}"struck"{bold}" bold"" words. ADDEDLINE "{strikethrough}"more\n"
  ```

- **FT-001 F15, block rewrite**: the record's file edit F15 of FT-001 (join a prose line to the next line that holds
  text, whatever it is: a fence opener, a code line, a list item): the batch md2gdoc's push plans for it, the block
  rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the block.- Alpha item one
  - - Alpha item one  
  ```

  The gdoc's paragraphs:

  ```text
  - "Para before the block.\n"
  + "Para before the block.- Alpha item one\n"
  - bullet(-) "Alpha item one\n"
  - bullet(-) "Gamma item three\n"
  + bullet(➔, {"underline": false}) "Gamma item three\n"
  ```

- **CB-024 F09, block rewrite**: the record's file edit F09 of CB-024 (a blank line and a line of text at the end of the
  content): the batch md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch.
  Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - 
  + ENDLINE here.
  ```

  The gdoc's paragraphs:

  ```text
  + "ENDLINE here.\n"
  ```

- **TL-001 F24, in place**: the record's file edit F24 of TL-001 (untick a ticked box): the batch in place md2gdoc's
  plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - [x] Beta task two  
  + - [ ] Beta task two  
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  ```

- **HD-515 F15, block rewrite**: the record's file edit F15 of HD-515 (join a prose line to the next line that holds
  text, whatever it is: a fence opener, a code line, a list item): the batch md2gdoc's push plans for it, the block
  rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para before the block.
  - 
  - ## **Beta section**
  + Para before the block.\#\# Beta section
  ```

  The gdoc's paragraphs:

  ```text
  - "Para before the block.\n"
  - HEADING_2 "Beta section\n"
  + "Para before the block.## Beta section\n"
  + "\n"
  ```

- **CB-231 F03, in place**: the record's file edit F03 of CB-231 (add a line after a code line): the batch in place
  md2gdoc's plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + ADDEDLINE = 9
  ```

  The gdoc's paragraphs:

  ```text
  + {fontSize,foregroundColor,Roboto Mono}"ADDEDLINE = 9\n"
  - {fontSize,foregroundColor,Roboto Mono}"\"\n"
  - {fontSize,foregroundColor,Roboto Mono}"\" "{fontSize,foregroundColor,Roboto Mono}"lead\n"
  - {fontSize,foregroundColor,Roboto Mono}"mid"{fontSize,foregroundColor,Roboto Mono}"\"dle\n"
  + {fontSize,foregroundColor,Roboto Mono}"\""{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"\" lead"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"mid\"dle\n"
  - {fontSize,foregroundColor,Roboto Mono}"# lead\n"
  - {fontSize,foregroundColor,Roboto Mono}"mid"{fontSize,foregroundColor,Roboto Mono}"#dle\n"
  - {fontSize,foregroundColor,Roboto Mono}"trail "{fontSize,foregroundColor,Roboto Mono}"#\n"
  + {fontSize,foregroundColor,Roboto Mono}"# lead"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"mid#dle"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"trail #\n"
  - {fontSize,foregroundColor,Roboto Mono}"'\n"
  - {fontSize,foregroundColor,Roboto Mono}"' "{fontSize,foregroundColor,Roboto Mono}"lead\n"
  - {fontSize,foregroundColor,Roboto Mono}"mid"{fontSize,foregroundColor,Roboto Mono}"'dle\n"
  + {fontSize,foregroundColor,Roboto Mono}"'"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"' lead"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"mid'dle\n"
  - {fontSize,foregroundColor,Roboto Mono}"trail +\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  + {fontSize,foregroundColor,Roboto Mono}"trail +"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"gamma = 3\n"
  ```


**E1 gdoc 5, CB-007** (input from cases.py, CB-007; the two runs agree byte for byte):

- **CB-007 F15, block rewrite**: the record's file edit F15 of CB-007 (join a prose line to the next line that holds
  text, whatever it is: a fence opener, a code line, a list item): the batch md2gdoc's push plans for it, the block
  rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para before the block.
  - 
  - ```
  - alpha = 1
  - beta = 2
  - gamma = 3
  - ```
  + Para before the block.    alpha \= 1 beta \= 2 gamma \= 3
  ```

  The gdoc's paragraphs:

  ```text
  - "Para before the block.\n"
  + "Para before the block.    alpha = 1 beta = 2 gamma = 3\n"
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = 1\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = 2\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = 3\n"
  - {foregroundColor}"\ue907""\n"
  ```


**E1 gdoc 6, CB-018** (input from cases.py, CB-018; the two runs agree byte for byte):

- **CB-018 F15, block rewrite**: the record's file edit F15 of CB-018 (join a prose line to the next line that holds
  text, whatever it is: a fence opener, a code line, a list item): the batch md2gdoc's push plans for it, the block
  rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para before the block.
  - 
  - - Item one holds a block:
  + Para before the block.- Item one holds a block:
  ```

  The gdoc's paragraphs:

  ```text
  - "Para before the block.\n"
  - "\n"
  - bullet(-) "Item one holds a block:\n"
  + "Para before the block.- Item one holds a block:\n"
  - bullet(-) "Item two.\n"
  + bullet(➔, {"underline": false}) "Item two.\n"
  ```


**E1 gdoc 7, CB-024** (input from cases.py, CB-024; the two runs agree byte for byte):

- **CB-024 F41, block rewrite**: the record's file edit F41 of CB-024 (delete everything): the batch md2gdoc's push
  plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - 
  - ```py
  - alpha = 1
  - beta = 2
  - ```
  - 
  - ```
  - gamma = 3
  - delta = 4
  - ```
  - 
  - 
  ```

  The gdoc's paragraphs:

  ```text
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  - {foregroundColor}"\ue907""\n"
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"gamma = 3\n"
  - {fontSize,foregroundColor,Roboto Mono}"delta = 4\n"
  - {foregroundColor}"\ue907""\n"
  ```


**E1 gdoc 8, TB-001, HD-001, HD-003, MA-001, CB-304, TL-001, LI-002, HD-539** (input from cases.py, TB-001, HD-001,
HD-003, MA-001, CB-304, TL-001, LI-002, HD-539, joined by a blank line each; the two runs agree byte for byte):

- **TB-001 F12, block rewrite**: the record's file edit F12 of TB-001 (delete a prose line): the batch md2gdoc's push
  plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para before the block.
  + 
  ```

  The gdoc's paragraphs:

  ```text
  - "Para before the block.\n"
  ```

- **HD-001 F32, block rewrite**: the record's file edit F32 of HD-001 (a heading's level changed: one more number sign):
  the batch md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - ## **Alpha heading here**
  + ### **Alpha heading here**
  ```

  The gdoc's paragraphs:

  ```text
  - HEADING_2 "Alpha heading here\n"
  + HEADING_3 "Alpha heading here\n"
  ```

- **HD-003 F03, block rewrite**: the record's file edit F03 of HD-003 (add a line after a heading line): the batch
  md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + 
  + ### **ADDEDLINE heading**
  ```

  The gdoc's paragraphs:

  ```text
  + HEADING_3 "ADDEDLINE heading\n"
  ```

- **MA-001 F03, block rewrite**: the record's file edit F03 of MA-001 (add a line after a math line): the batch
  md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - A line with \$\\sqrt{3x-1}+(1+x)^2\$ alpha math in it.
  + A line with \$\\sqrt{3x-1}+(1+x)^2\$ alpha math in it. ADDEDLINE \$x^2\$
  ```

  The gdoc's paragraphs:

  ```text
  - "A line with $\\sqrt{3x-1}+(1+x)^2$ alpha math in it.\n"
  + "A line with $\\sqrt{3x-1}+(1+x)^2$ alpha math in it. ADDEDLINE $x^2$\n"
  ```

- **CB-304 F03, in place**: the record's file edit F03 of CB-304 (add a line after a code line): the batch in place
  md2gdoc's plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + ADDEDLINE = 9
  ```

  The gdoc's paragraphs:

  ```text
  - {fontSize,foregroundColor,Roboto Mono}"\u05e9\u05dc\u05d5\u05dd = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  - {fontSize,foregroundColor,Roboto Mono}"\u0645\u0631\u062d\u0628\u0627 = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  - {fontSize,foregroundColor,Roboto Mono}"a\u200eb\u200fc = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  - {fontSize,foregroundColor,Roboto Mono}"over\u202eride\u202c = "{fontSize,foregroundColor,Roboto Mono}"4\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  + {fontSize,foregroundColor,Roboto Mono}"ADDEDLINE = 9"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"\u05e9\u05dc\u05d5\u05dd = 1"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"\u0645\u0631\u062d\u0628\u0627 = 2"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"a\u200eb\u200fc = 3"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"over\u202eride\u202c = 4"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"gamma = 3\n"
  ```

- **TL-001 F07, block rewrite**: the record's file edit F07 of TL-001 (join a task item line to the next line, which
  holds text and is no fence line): the batch md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as
  read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - [ ] Alpha task one  
  - - [x] Beta task two  
  + - [ ] Alpha task one- \[x\] Beta task two  
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Alpha task one\n"
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Gamma task three\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Alpha task one- [x] Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Gamma task three\n"
  ```

- **LI-002 F07, block rewrite**: the record's file edit F07 of LI-002 (join a list item line to the next line, which
  holds text and is no fence line): the batch md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as
  read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - 1. Alpha item one  
  - 2. Beta item two  
  - 3. Gamma item three
  + 1. Alpha item one2. Beta item two  
  + 2. Gamma item three
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(DECIMAL) "Alpha item one\n"
  - bullet(DECIMAL) "Beta item two\n"
  - bullet(DECIMAL) "Gamma item three\n"
  + bullet(DECIMAL, {"underline": false}) "Alpha item one2. Beta item two\n"
  + bullet(DECIMAL, {"underline": false}) "Gamma item three\n"
  ```

- **HD-539 F03, block rewrite**: the record's file edit F03 of HD-539 (add a line after a heading line): the batch
  md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + ADDEDLINE \= 9
  + 
  ```

  The gdoc's paragraphs:

  ```text
  + "ADDEDLINE = 9\n"
  + "\n"
  ```


**E1 gdoc 9, CB-001, HD-001, CB-305, CB-391, CB-030** (input from cases.py, CB-001, HD-001, CB-305, CB-391, CB-030,
joined by a blank line each; the two runs agree byte for byte):

- **CB-001 F12, block rewrite**: the record's file edit F12 of CB-001 (delete a prose line): the batch md2gdoc's push
  plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para before the block.
  + 
  ```

  The gdoc's paragraphs:

  ```text
  - "Para before the block.\n"
  ```

- **HD-001 F06, block rewrite**: the record's file edit F06 of HD-001 (split a heading line in two): the batch md2gdoc's
  push plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - ## **Alpha heading here**
  + ## **Alpha**
  + 
  + heading here
  ```

  The gdoc's paragraphs:

  ```text
  - HEADING_2 "Alpha heading here\n"
  + HEADING_2 "Alpha\n"
  + "heading here\n"
  + "\n"
  ```

- **CB-030 F22, block rewrite**: the record's file edit F22 of CB-030 (delete a whole fenced block, its fence lines
  included): the batch md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch.
  Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para before the block.
  + Para before the block.  
  - ```py
  - alpha = 1
  - beta = 2
  - gamma = 3
  - ```
  - 
  - 
  ```

  The gdoc's paragraphs:

  ```text
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  - {foregroundColor}"\ue907""\n"
  ```

- **CB-305 F03, in place**: the record's file edit F03 of CB-305 (add a line after a code line): the batch in place
  md2gdoc's plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + ADDEDLINE = 9
  ```

  The gdoc's paragraphs:

  ```text
  - {fontSize,foregroundColor,Roboto Mono}"nb\u00a0sp = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  - {fontSize,foregroundColor,Roboto Mono}"narrow\u202fnb = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  - {fontSize,foregroundColor,Roboto Mono}"fig\u2007ure = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  - {fontSize,foregroundColor,Roboto Mono}"\u00a0lead and trail\u00a0\n"
  - {fontSize,foregroundColor,Roboto Mono}"gamma = "{fontSize,foregroundColor,Roboto Mono}"3\n"
  + {fontSize,foregroundColor,Roboto Mono}"ADDEDLINE = 9"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"nb\u00a0sp = 1"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"narrow\u202fnb = 2"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"fig\u2007ure = 3\n"
  + {fontSize,foregroundColor,Roboto Mono}"\u00a0lead and trail\u00a0"{fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"gamma = 3\n"
  ```

- **CB-391 F22, block rewrite**: the record's file edit F22 of CB-391 (delete a whole fenced block, its fence lines
  included): the batch md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch.
  Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - ```py
  - alpha = 1
  - beta = 2
  - ```
  - 
  ```

  The gdoc's paragraphs:

  ```text
  - {foregroundColor}"\ue907"{fontSize,foregroundColor,Roboto Mono}"alpha = "{fontSize,foregroundColor,Roboto Mono}"1\n"
  - {fontSize,foregroundColor,Roboto Mono}"beta = "{fontSize,foregroundColor,Roboto Mono}"2\n"
  - {foregroundColor}"\ue907""\n"
  ```


**E1 gdoc 10, CB-031, HD-560** (input from cases.py, CB-031, HD-560, joined by a blank line each; the two runs agree
byte for byte):

- **CB-031 F12, in place**: the record's file edit F12 of CB-031 (delete a prose line): the batch in place md2gdoc's
  plan_b plans for it, its shapes proven or not, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para before the block.
  - 
  ```

  The gdoc's paragraphs:

  ```text
  - "Para before the block.\n"
  - "\n"
  ```

- **HD-560 F03, block rewrite**: the record's file edit F03 of HD-560 (add a line after a heading line): the batch
  md2gdoc's push plans for it, the block rewrite's guard off, on the gdoc as read, one batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + 
  + ADDEDLINE \= 9
  ```

  The gdoc's paragraphs:

  ```text
  + "ADDEDLINE = 9\n"
  ```


## E2: recipes no batch exists for, by hand

Asked: By requests written by hand: a nested list rebuilt; a bullet list made numbered and back; a loose list; a table
made by insertTable with its cells filled in the same batch, and a table deleted; a hard break by U+000B in a rebuilt
paragraph; a quote by indent; two lists side by side, and a numbered list inside a bullet.

Measured: 3 measurements, each on two gdocs; the two runs agree in all 3. The file is [item-E2.json](item-E2.json).

Gathered from the file:

- E2 lists, run A: `nested`: the model gives the same gdoc and the same export; the step left what its file asks for:
  yes. `numbered`: the model gives the same gdoc and the same export; the step left what its file asks for: no, wrong at
  `Nu item one`, `Rho item one`, `Sigma item two`, `Tau item three`. `bullets again`: the model gives the same gdoc and
  the same export; the step left what its file asks for: no, wrong at `Kappa item one`, `Lambda item two`,
  `Mu item three`, `Rho item one` and 2 more. `loose`: the model gives the same gdoc and the same export; the step left
  what its file asks for: yes (3 units wrong before it).
- E2 tables, quotes and a hard break, run A: `table deleted`: the model gives the same gdoc and the same export; the
  step left what its file asks for: yes. `table made`: the model gives the same gdoc and the same export; the step left
  what its file asks for: yes. `hard break`: the model gives the same gdoc and the same export; the step left what its
  file asks for: yes. `quotes`: the model gives the same gdoc and the same export; the step left what its file asks for:
  yes.
- E2 two lists side by side, run A: `first item numbered`: the model gives the same gdoc and the same export; the step
  left what its file asks for: yes. `first item another bullet`: the model gives the same gdoc and the same export; the
  step left what its file asks for: yes. `two lists, one preset`: the model gives the same gdoc and the same export; the
  step left what its file asks for: no, wrong at `Omicron item three`, `Pi item four`. `two lists, made apart`: the
  model gives the same gdoc and the same export; the step left what its file asks for: no, wrong at `Tau item three`,
  `Phi item four` (2 units wrong before it). `numbered inside a bullet`: the model gives the same gdoc and the same
  export; the step left what its file asks for: no, wrong at `Chi item one`, `Digamma item four` (4 units wrong before
  it).

**E2 lists** (input from live.py: four `-` lists between paragraphs, the first nested; the two runs agree byte for
byte):

- **nested**: the block rewrite's order by hand: the text deleted and inserted, NORMAL_TEXT, `deleteParagraphBullets`,
  RESET_PARAGRAPH, one `createParagraphBullets` over the items, each behind a tab for each level, two side by side at
  the second level, then the off styles and RESET_TEXT, and `bold` on a nested item's word at its place once the tabs
  are gone. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - Alpha item one  
  -   - Beta item two  
  -     - Gamma item three  
  - - Delta item four
  + * Alpha item one  
  +   * Beta item **new**  
  +     * Gamma item three  
  +     * Zeta item deep  
  + * Delta item four
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  - bullet(-) "Beta item two\n"
  - bullet(-) "Gamma item three\n"
  - bullet(-) "Delta item four\n"
  + bullet(●, {"underline": false}) "Alpha item one\n"
  + bullet(○, {"underline": false}) "Beta item "{bold}"new\n"
  + bullet(■, {"underline": false}) "Gamma item three\n"
  + bullet(■, {"underline": false}) "Zeta item deep\n"
  + bullet(●, {"underline": false}) "Delta item four\n"
  ```

- **numbered**: `createParagraphBullets` NUMBERED_DECIMAL_ALPHA_ROMAN alone over the second list and over the third.
  Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - Kappa item one  
  - - Lambda item two  
  - - Mu item three
  + 1. Kappa item one  
  + 2. Lambda item two  
  + 3. Mu item three
  - - Nu item one  
  - - Xi item two  
  - - Omicron item three
  + 4. Nu item one  
  + 5. Xi item two  
  + 6. Omicron item three
  - - Rho item one  
  - - Sigma item two  
  - - Tau item three
  + 7. Rho item one  
  + 8. Sigma item two  
  + 9. Tau item three
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(-) "Kappa item one\n"
  - bullet(-) "Lambda item two\n"
  - bullet(-) "Mu item three\n"
  + bullet(DECIMAL) "Kappa item one\n"
  + bullet(DECIMAL) "Lambda item two\n"
  + bullet(DECIMAL) "Mu item three\n"
  - bullet(-) "Nu item one\n"
  - bullet(-) "Xi item two\n"
  - bullet(-) "Omicron item three\n"
  + bullet(DECIMAL) "Nu item one\n"
  + bullet(DECIMAL) "Xi item two\n"
  + bullet(DECIMAL) "Omicron item three\n"
  - bullet(-) "Rho item one\n"
  - bullet(-) "Sigma item two\n"
  - bullet(-) "Tau item three\n"
  + bullet(DECIMAL) "Rho item one\n"
  + bullet(DECIMAL) "Sigma item two\n"
  + bullet(DECIMAL) "Tau item three\n"
  ```

- **bullets again**: `createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE alone over the third list. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - 1. Kappa item one  
  - 2. Lambda item two  
  - 3. Mu item three
  + * Kappa item one  
  + * Lambda item two  
  + * Mu item three
  - 4. Nu item one  
  - 5. Xi item two  
  - 6. Omicron item three
  + * Nu item one  
  + * Xi item two  
  + * Omicron item three
  - 7. Rho item one  
  - 8. Sigma item two  
  - 9. Tau item three
  + * Rho item one  
  + * Sigma item two  
  + * Tau item three
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(DECIMAL) "Kappa item one\n"
  - bullet(DECIMAL) "Lambda item two\n"
  - bullet(DECIMAL) "Mu item three\n"
  + bullet(●) "Kappa item one\n"
  + bullet(●) "Lambda item two\n"
  + bullet(●) "Mu item three\n"
  - bullet(DECIMAL) "Nu item one\n"
  - bullet(DECIMAL) "Xi item two\n"
  - bullet(DECIMAL) "Omicron item three\n"
  + bullet(●) "Nu item one\n"
  + bullet(●) "Xi item two\n"
  + bullet(●) "Omicron item three\n"
  - bullet(DECIMAL) "Rho item one\n"
  - bullet(DECIMAL) "Sigma item two\n"
  - bullet(DECIMAL) "Tau item three\n"
  + bullet(●) "Rho item one\n"
  + bullet(●) "Sigma item two\n"
  + bullet(●) "Tau item three\n"
  ```

- **loose**: the block rewrite's order by hand: the text deleted and inserted, NORMAL_TEXT, `deleteParagraphBullets`,
  RESET_PARAGRAPH, one `createParagraphBullets` over the items and the empty paragraphs between them, the bullet taken
  off each empty paragraph, its indent 36 PT and its space 0, `spacingMode` NEVER_COLLAPSE on each item. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - * Sigma item two  
  +     
  + * Sigma item new  
  +     
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(●) "Rho item one\n"
  - bullet(●) "Sigma item two\n"
  - bullet(●) "Tau item three\n"
  + bullet(●, {"underline": false}) "Rho item one\n"
  + "\n"
  + bullet(●, {"underline": false}) "Sigma item new\n"
  + "\n"
  + bullet(●, {"underline": false}) "Tau item three\n"
  ```


**E2 tables, quotes and a hard break** (input from live.py: a table and a quote between paragraphs; the two runs agree
byte for byte):

- **table deleted**: `deleteContentRange` from the table's start to the end of the empty paragraph after it. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - 
  - | Name | Value |
  - | :---- | :---- |
  - | alpha cell | one |
  - | gamma cell | three |
  ```

  The gdoc's paragraphs:

  ```text
  - "\n"
  - cell 0,0: {bold}"Name\n"
  - cell 0,1: {bold}"Value\n"
  - cell 1,0: "alpha cell\n"
  - cell 1,1: "one\n"
  - cell 2,0: "gamma cell\n"
  - cell 2,1: "three\n"
  ```

- **table made**: one batch: `insertTable` of 3 rows and 2 columns at the empty paragraph after
  `Para before the block.`, `insertText` in each cell, the last first, `bold` on the first row's words. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + 
  + | Kind | Amount |
  + | :---- | :---- |
  + | delta cell | two |
  + | zeta cell | four |
  ```

  The gdoc's paragraphs:

  ```text
  + "\n"
  + cell 0,0: {bold}"Kind\n"
  + cell 0,1: {bold}"Amount\n"
  + cell 1,0: "delta cell\n"
  + cell 1,1: "two\n"
  + cell 2,0: "zeta cell\n"
  + cell 2,1: "four\n"
  ```

- **hard break**: the block rewrite's order by hand: the text deleted and inserted, NORMAL_TEXT,
  `deleteParagraphBullets`, RESET_PARAGRAPH, the off styles and RESET_TEXT, a U+000B in the new text. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para two here.
  + Para two  
  + here.
  ```

  The gdoc's paragraphs:

  ```text
  - "Para two here.\n"
  + "Para two\u000bhere.\n"
  ```

- **quotes**: one batch: a new quote, `insertText` after two newlines and `updateParagraphStyle` with indentStart,
  indentFirstLine and indentEnd 30 PT; the quote above it by the block rewrite's order by hand: the text deleted and
  inserted, NORMAL_TEXT, `deleteParagraphBullets`, RESET_PARAGRAPH, the same three indents; and `pinTableHeaderRows` of
  one row on the new table. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - > Alpha quote one.
  + > Alpha quote changed.
  + > Delta quote new.
  + 
  ```

  The gdoc's paragraphs:

  ```text
  - "Alpha quote one.\n"
  + "Alpha quote changed.\n"
  + "Delta quote new.\n"
  + "\n"
  ```


**E2 two lists side by side** (input from live.py: five `-` lists between paragraphs; the two runs agree byte for byte):

- **first item numbered**: `deleteParagraphBullets`, RESET_PARAGRAPH and `createParagraphBullets`
  NUMBERED_DECIMAL_ALPHA_ROMAN over the first item alone. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - Alpha item one  
  + 1. Alpha item one  
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(-) "Alpha item one\n"
  + bullet(DECIMAL, {"underline": false}) "Alpha item one\n"
  ```

- **first item another bullet**: the same over the second list's first item with BULLET_DISC_CIRCLE_SQUARE. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - Kappa item one  
  + * Kappa item one  
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(-) "Kappa item one\n"
  + bullet(●, {"underline": false}) "Kappa item one\n"
  ```

- **two lists, one preset**: the block rewrite's order by hand: the text deleted and inserted, NORMAL_TEXT,
  `deleteParagraphBullets`, RESET_PARAGRAPH, `createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE over the last two items,
  then over the first two. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - Nu item one  
  - - Xi item two  
  - - Omicron item three  
  - - Pi item four
  + * Nu item one  
  + * Xi item two  
  + * Omicron item three  
  + * Pi item four
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(-) "Nu item one\n"
  - bullet(-) "Xi item two\n"
  - bullet(-) "Omicron item three\n"
  - bullet(-) "Pi item four\n"
  + bullet(●, {"underline": false}) "Nu item one\n"
  + bullet(●, {"underline": false}) "Xi item two\n"
  + bullet(●, {"underline": false}) "Omicron item three\n"
  + bullet(●, {"underline": false}) "Pi item four\n"
  ```

- **two lists, made apart**: the same, a paragraph `sep` between the two lists while their bullets are made, deleted
  last in the batch. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - Rho item one  
  - - Sigma item two  
  - - Tau item three  
  - - Phi item four
  + * Rho item one  
  + * Sigma item two  
  + * Tau item three  
  + * Phi item four
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(-) "Rho item one\n"
  - bullet(-) "Sigma item two\n"
  - bullet(-) "Tau item three\n"
  - bullet(-) "Phi item four\n"
  + bullet(●, {"underline": false}) "Rho item one\n"
  + bullet(●, {"underline": false}) "Sigma item two\n"
  + bullet(●, {"underline": false}) "Tau item three\n"
  + bullet(●, {"underline": false}) "Phi item four\n"
  ```

- **numbered inside a bullet**: the block rewrite's order by hand: the text deleted and inserted, NORMAL_TEXT,
  `deleteParagraphBullets`, RESET_PARAGRAPH, `createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE over the four items, two
  behind a tab, then NUMBERED_DECIMAL_ALPHA_ROMAN over those two. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - - Chi item one  
  - - Psi item two  
  - - Omega item three  
  - - Digamma item four
  + 1. Chi item one  
  +    1. Psi item two  
  +    2. Omega item three  
  + 2. Digamma item four
  ```

  The gdoc's paragraphs:

  ```text
  - bullet(-) "Chi item one\n"
  - bullet(-) "Psi item two\n"
  - bullet(-) "Omega item three\n"
  - bullet(-) "Digamma item four\n"
  + bullet(DECIMAL, {"underline": false}) "Chi item one\n"
  + bullet(ALPHA, {"underline": false}) "Psi item two\n"
  + bullet(ALPHA, {"underline": false}) "Omega item three\n"
  + bullet(DECIMAL, {"underline": false}) "Digamma item four\n"
  ```


## E3: each recipe's md imported by Google

Asked: The file each gdoc of E2 ends at, imported by Google, to compare with what its requests left.

Measured: 3 measurements, each on one gdoc, as the list asks. The file is [item-E3.json](item-E3.json).

Gathered from the file:

- E3 lists, imported: the requests' gdoc has other paragraphs, styles or lists as Google's import and another export;
  every field that differs, the requests' against the import's: the bullet's text style: {"underline":false} against {}
  (on `Alpha item one`, `Beta item new`, `Gamma item three`, `Zeta item deep`, `Delta item four`, `Rho item one` and 2
  more); text: [["Beta item ",{}],["new\n",{"bold":true}]] against [["Beta item ",{}],["new",{"bold":true}],["\n",{}]]
  (on `Beta item new`); glyph: {"glyphFormat":"%0","glyphSymbol":"●","startNumber":1} against
  {"glyphFormat":"%0.","glyphType":"DECIMAL","startNumber":1} (on `Kappa item one`, `Lambda item two`, `Mu item three`);
  list: 2 against 3 (on `Nu item one`, `Xi item two`, `Omicron item three`).
- E3 tables, quotes and a hard break, imported: the requests' gdoc has the same paragraphs, styles and lists as Google's
  import and the same export; every field that differs, the requests' against the import's: avoidWidowAndOrphan: false
  against none (on `Kind`, `Amount`, `delta cell`, `two`, `zeta cell`, `four`); borderBetween:
  {"color":{},"dashStyle":"SOLID","padding":{"unit":"PT"},"width":{"unit":"PT"}} against none (on `Kind`, `Amount`,
  `delta cell`, `two`, `zeta cell`, `four`); borderBottom:
  {"color":{},"dashStyle":"SOLID","padding":{"unit":"PT"},"width":{"unit":"PT"}} against none (on `Kind`, `Amount`,
  `delta cell`, `two`, `zeta cell`, `four`); borderLeft:
  {"color":{},"dashStyle":"SOLID","padding":{"unit":"PT"},"width":{"unit":"PT"}} against none (on `Kind`, `Amount`,
  `delta cell`, `two`, `zeta cell`, `four`); borderRight:
  {"color":{},"dashStyle":"SOLID","padding":{"unit":"PT"},"width":{"unit":"PT"}} against none (on `Kind`, `Amount`,
  `delta cell`, `two`, `zeta cell`, `four`); borderTop:
  {"color":{},"dashStyle":"SOLID","padding":{"unit":"PT"},"width":{"unit":"PT"}} against none (on `Kind`, `Amount`,
  `delta cell`, `two`, `zeta cell`, `four`); indentEnd: 0 PT against none (on `Kind`, `Amount`, `delta cell`, `two`,
  `zeta cell`, `four`); indentFirstLine: 0 PT against none (on `Kind`, `Amount`, `delta cell`, `two`, `zeta cell`,
  `four`); indentStart: 0 PT against none (on `Kind`, `Amount`, `delta cell`, `two`, `zeta cell`, `four`);
  keepLinesTogether: false against none (on `Kind`, `Amount`, `delta cell`, `two`, `zeta cell`, `four`); keepWithNext:
  false against none (on `Kind`, `Amount`, `delta cell`, `two`, `zeta cell`, `four`); lineSpacing: 100 against none (on
  `Kind`, `Amount`, `delta cell`, `two`, `zeta cell`, `four`); pageBreakBefore: false against none (on `Kind`, `Amount`,
  `delta cell`, `two`, `zeta cell`, `four`); shading: {"backgroundColor":{}} against none (on `Kind`, `Amount`,
  `delta cell`, `two`, `zeta cell`, `four`); spaceAbove: 0 PT against none (on `Kind`, `Amount`, `delta cell`, `two`,
  `zeta cell`, `four`); spaceBelow: 0 PT against none (on `Kind`, `Amount`, `delta cell`, `two`, `zeta cell`, `four`);
  spacingMode: "COLLAPSE_LISTS" against none (on `Kind`, `Amount`, `delta cell`, `two`, `zeta cell`, `four`);
  indentFirstLine: none against 0 PT (on ``); indentStart: none against 0 PT (on ``); spaceAbove: none against 0 PT (on
  ``); spaceBelow: none against 0 PT (on ``).
- E3 two lists side by side, imported: the requests' gdoc has other paragraphs, styles or lists as Google's import and
  another export; every field that differs, the requests' against the import's: the bullet's text style:
  {"underline":false} against {} (on `Alpha item one`, `Kappa item one`, `Nu item one`, `Xi item two`,
  `Omicron item three`, `Pi item four` and 8 more); list: 2 against 4 (on `Lambda item two`, `Mu item three`); list: 4
  against 5 (on `Nu item one`, `Xi item two`); list: 5 against 6 (on `Omicron item three`, `Pi item four`); glyph:
  {"glyphFormat":"%0","glyphSymbol":"●","startNumber":1} against {"glyphFormat":"%0","glyphSymbol":"-","startNumber":1}
  (on `Omicron item three`, `Pi item four`, `Tau item three`, `Phi item four`); list: 6 against 7 (on `Rho item one`,
  `Sigma item two`); list: 7 against 8 (on `Tau item three`, `Phi item four`); list: 8 against 9 (on `Chi item one`,
  `Psi item two`, `Omega item three`, `Digamma item four`); glyph:
  {"glyphFormat":"%0.","glyphType":"DECIMAL","startNumber":1} against
  {"glyphFormat":"%0","glyphSymbol":"●","startNumber":1} (on `Chi item one`, `Digamma item four`); glyph:
  {"glyphFormat":"%1.","glyphType":"ALPHA","startNumber":1} against
  {"glyphFormat":"%1.","glyphType":"DECIMAL","startNumber":1} (on `Psi item two`, `Omega item three`).

**E3 lists, imported** (input from the file `E2 lists` ends at, imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block.
  
  * Alpha item one  
    * Beta item **new**  
      * Gamma item three  
      * Zeta item deep  
  * Delta item four
  
  Para two here.
  
  1. Kappa item one  
  2. Lambda item two  
  3. Mu item three
  
  Para three here.
  
  * Nu item one  
  * Xi item two  
  * Omicron item three
  
  Para four here.
  
  * Rho item one  
      
  * Sigma item new  
      
  * Tau item three
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  bullet(●) "Alpha item one\n"
  bullet(○) "Beta item "{bold}"new""\n"
  bullet(■) "Gamma item three\n"
  bullet(■) "Zeta item deep\n"
  bullet(●) "Delta item four\n"
  "\n"
  "Para two here.\n"
  "\n"
  bullet(DECIMAL) "Kappa item one\n"
  bullet(DECIMAL) "Lambda item two\n"
  bullet(DECIMAL) "Mu item three\n"
  "\n"
  "Para three here.\n"
  "\n"
  bullet(●) "Nu item one\n"
  bullet(●) "Xi item two\n"
  bullet(●) "Omicron item three\n"
  "\n"
  "Para four here.\n"
  "\n"
  bullet(●) "Rho item one\n"
  "\n"
  bullet(●) "Sigma item new\n"
  "\n"
  bullet(●) "Tau item three\n"
  "\n"
  "Para after the block.\n"
  ```


**E3 tables, quotes and a hard break, imported** (input from the file `E2 tables, quotes and a hard break` ends at,
imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block.
  
  | Kind | Amount |
  | :---- | :---- |
  | delta cell | two |
  | zeta cell | four |
  
  Para two  
  here.
  
  Para three here.
  
  > Alpha quote changed.
  
  Para four here.
  
  > Delta quote new.
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  cell 0,0: {bold}"Kind\n"
  cell 0,1: {bold}"Amount\n"
  cell 1,0: "delta cell\n"
  cell 1,1: "two\n"
  cell 2,0: "zeta cell\n"
  cell 2,1: "four\n"
  "\n"
  "Para two\u000bhere.\n"
  "\n"
  "Para three here.\n"
  "\n"
  "Alpha quote changed.\n"
  "\n"
  "Para four here.\n"
  "\n"
  "Delta quote new.\n"
  "\n"
  "Para after the block.\n"
  ```


**E3 two lists side by side, imported** (input from the file `E2 two lists side by side` ends at, imported; one run):

- The import: the model's import gives the same gdoc and the same export.

  The export:

  ```text
  Para before the block.
  
  1. Alpha item one  
  - Beta item two  
  - Gamma item three
  
  Para two here.
  
  * Kappa item one  
  - Lambda item two  
  - Mu item three
  
  Para three here.
  
  * Nu item one  
  * Xi item two  
  - Omicron item three  
  - Pi item four
  
  Para four here.
  
  * Rho item one  
  * Sigma item two  
  - Tau item three  
  - Phi item four
  
  Para five here.
  
  * Chi item one  
    1. Psi item two  
    2. Omega item three  
  * Digamma item four
  
  Para after the block.
  ```

  The gdoc's paragraphs:

  ```text
  "Para before the block.\n"
  "\n"
  bullet(DECIMAL) "Alpha item one\n"
  bullet(-) "Beta item two\n"
  bullet(-) "Gamma item three\n"
  "\n"
  "Para two here.\n"
  "\n"
  bullet(●) "Kappa item one\n"
  bullet(-) "Lambda item two\n"
  bullet(-) "Mu item three\n"
  "\n"
  "Para three here.\n"
  "\n"
  bullet(●) "Nu item one\n"
  bullet(●) "Xi item two\n"
  bullet(-) "Omicron item three\n"
  bullet(-) "Pi item four\n"
  "\n"
  "Para four here.\n"
  "\n"
  bullet(●) "Rho item one\n"
  bullet(●) "Sigma item two\n"
  bullet(-) "Tau item three\n"
  bullet(-) "Phi item four\n"
  "\n"
  "Para five here.\n"
  "\n"
  bullet(●) "Chi item one\n"
  bullet(DECIMAL) "Psi item two\n"
  bullet(DECIMAL) "Omega item three\n"
  bullet(●) "Digamma item four\n"
  "\n"
  "Para after the block.\n"
  ```


## E4: the literal form: beside it, in it, other marks, before the footer

Asked: By requests (hole W6): a word changed in a literal's line and in the paragraph before it, a unit put in or
deleted beside it; a person's edits inside it, imitated by requests; the marks, rules, two-line quote and fence word not
measured so far; a literal between a paragraph and the footer.

Measured: 3 measurements, each on two gdocs; the two runs agree in all 3. The file is [item-E4.json](item-E4.json).

Gathered from the file:

- E4 beside a literal, run A: `literal`: the model gives the same gdoc and the same export; the step left what its file
  asks for: yes. `word in its line`: the model gives the same gdoc and the same export; the step left what its file asks
  for: yes. `word in its paragraph`: the model gives the same gdoc and the same export; the step left what its file asks
  for: yes. `units beside it`: the model gives the same gdoc and the same export; the step left what its file asks for:
  yes. `units beside it deleted`: the model gives the same gdoc and the same export; the step left what its file asks
  for: yes. `line added, fence word changed`: the model gives the same gdoc and the same export; the step left what its
  file asks for: yes. `blank line, closing fence deleted`: the model gives the same gdoc and the same export; the step
  left what its file asks for: no, wrong at `Para two there. ```js qq = 2`, `rr = 3`, `Para after the block.`.
- E4 other marks, rules and a quote of two lines, run A: `literals`: the model gives the same gdoc and the same export;
  the step left what its file asks for: no, wrong at
  `Para one here. ```js f(a, b); x: y! z? ~`, `Para two here. ***`, `Para three here. ___`, `Para four here.` and 5 
  more. `words`: the model gives the same gdoc and the same export; the step left what its file asks for: no, wrong at 
  `Para one here. ```js f(a, b); x: y! w? ~`,
  `Para two here.`, `Para three there. ___`, `Para four here.` and 3 more (1 units wrong before it).
- E4 a literal before the footer, run A: `literal`: the model gives the same gdoc and the same export; md2gdoc's closing
  check passed; the step left what its file asks for: yes. `word in its line`: the model gives the same gdoc and the
  same export; the step left what its file asks for: yes.

**E4 beside a literal** (input from live.py: three paragraphs; the two runs agree byte for byte):

- **literal**: `insertText` of `\n```python\nqq = 1\n```` at the end of `Para two here.`, as md2gdoc's writer puts a new
  code block in. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para two here.
  + Para two here.  
  + \`\`\`python  
  + qq \= 1  
  + \`\`\`
  ```

  The gdoc's paragraphs:

  ```text
  + "```python\n"
  + "qq = 1\n"
  + "```\n"
  ```

- **word in its line**: `1` made `2` in the literal's line, `deleteContentRange` and `insertText`. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - qq \= 1  
  + qq \= 2  
  ```

  The gdoc's paragraphs:

  ```text
  - "qq = 1\n"
  + "qq = 2\n"
  ```

- **word in its paragraph**: `here.` made `there.` in the paragraph the literal is joined to, the same two. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para two here.  
  + Para two there.  
  ```

  The gdoc's paragraphs:

  ```text
  - "Para two here.\n"
  + "Para two there.\n"
  ```

- **units beside it**: one batch: a paragraph and an empty one put in at the start of the paragraph after the literal,
  and at the start of the paragraph it is joined to. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  + 
  + Delta new words.
  + Zeta new words.
  + 
  ```

  The gdoc's paragraphs:

  ```text
  + "\n"
  + "Delta new words.\n"
  + "Zeta new words.\n"
  + "\n"
  ```

- **units beside it deleted**: one batch: both deleted again, each with its break and the empty paragraph after it.
  Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - 
  - Delta new words.
  - Zeta new words.
  - 
  ```

  The gdoc's paragraphs:

  ```text
  - "\n"
  - "Delta new words.\n"
  - "Zeta new words.\n"
  - "\n"
  ```

- **line added, fence word changed**: standing for a person's edit, by a gdocs API request: one batch: `insertText` of
  `\nrr = 3` at the end of the literal's line, and `python` made `js` on the opening fence, `deleteContentRange` and
  `insertText`. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - \`\`\`python  
  + \`\`\`js  
  + rr \= 3  
  ```

  The gdoc's paragraphs:

  ```text
  - "```python\n"
  + "```js\n"
  + "rr = 3\n"
  ```

- **blank line, closing fence deleted**: standing for a person's edit, by a gdocs API request: one batch: the closing
  fence's paragraph deleted with the newline before it, and `insertText` of a newline at the end of the first code line.
  Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - qq \= 2  
  - rr \= 3  
  - \`\`\`
  + qq \= 2
  + 
  + rr \= 3
  ```

  The gdoc's paragraphs:

  ```text
  + "\n"
  - "```\n"
  ```


**E4 other marks, rules and a quote of two lines** (input from live.py: five paragraphs; the two runs agree byte for
byte):

- **literals**: one batch, the last first: at the ends of the first four paragraphs, after one newline, a code block
  with the fence word `js` and the marks `( ) , : ; ! ? ~ / " '` in its line, `***`, `___`, and a quote of two lines.
  Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para one here.
  + Para one here.  
  + \`\`\`js  
  + f(a, b); x: y\! z? \~ / "q" 'r'  
  + \`\`\`
  - Para two here.
  + Para two here.  
  + \*\*\*
  - Para three here.
  + Para three here.  
  + \_\_\_
  - Para four here.
  + Para four here.  
  + \> Delta quote one  
  + \> epsilon quote two
  ```

  The gdoc's paragraphs:

  ```text
  + "```js\n"
  + "f(a, b); x: y! z? ~ / \"q\" 'r'\n"
  + "```\n"
  + "***\n"
  + "___\n"
  + "> Delta quote one\n"
  + "> epsilon quote two\n"
  ```

- **words**: one batch, `deleteContentRange` and `insertText` each: a word of the code line, of the paragraph before the
  second rule, and of each line of the quote; the first rule's line deleted with the newline that joins it to its
  paragraph. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - f(a, b); x: y\! z? \~ / "q" 'r'  
  + f(a, b); x: y\! w? \~ / "q" 'r'  
  - Para two here.  
  - \*\*\*
  + Para two here.
  - Para three here.  
  + Para three there.  
  - \> Delta quote one  
  - \> epsilon quote two
  + \> Delta quote uno  
  + \> epsilon quote due
  ```

  The gdoc's paragraphs:

  ```text
  - "f(a, b); x: y! z? ~ / \"q\" 'r'\n"
  + "f(a, b); x: y! w? ~ / \"q\" 'r'\n"
  - "***\n"
  - "Para three here.\n"
  + "Para three there.\n"
  - "> Delta quote one\n"
  - "> epsilon quote two\n"
  + "> Delta quote uno\n"
  + "> epsilon quote due\n"
  ```


**E4 a literal before the footer** (input from live.py: two paragraphs and the footer as md2gdoc's `with_footer` writes
it, its link FT-562's; the two runs agree byte for byte):

- **literal**: a code block added at the end of the file's text: the batch md2gdoc's plan_b plans for it. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - Para two here.
  + Para two here.  
  + \`\`\`python  
  + qq \= 1  
  + \`\`\`
  ```

  The gdoc's paragraphs:

  ```text
  + "```python\n"
  + "qq = 1\n"
  + "```\n"
  ```

- **word in its line**: `1` made `2` in the literal's line, `deleteContentRange` and `insertText`. Applied.
  The model gives the same gdoc and the same export.

  The export:

  ```text
  - qq \= 1  
  + qq \= 2  
  ```

  The gdoc's paragraphs:

  ```text
  - "qq = 1\n"
  + "qq = 2\n"
  ```


## F1: the md edits newly written, by md2gdoc's own sync

Asked: Whether md2gdoc's own `sync`, every guard on, leaves the gdoc and the export the model says, for the recorded md
edits it writes since the second live run's shapes were admitted: one edit for each distinct sequence of request shapes
the cap leaves room for, chosen by [live7_select.py](../../../chadkit/work/PT-066/live7_select.py), several in one sync;
and the kinds of batch no recorded edit holds.

Measured: 9 measurements, each on two gdocs; the two runs agree in all 9. The file is [item-F1.json](item-F1.json).

Gathered from the file:

- F1 gdoc 1, CB-288 and 19 more, run A:
  `CB-231 F03 CB-232 F03 CB-284 F03 CS-503 F11 CB-286 F03 CB-291 F03 CB-306 F03 CB-290 F03 CB-304 F03 CB-305 F03 CB-114 
  F03 CB-289 F03 CS-504 F03 CB-282 F03 CB-009 F06 CB-012 F06`:
  exit 0, 309 requests, closing check passed; against the model every field the same; the gdoc holds the md: yes;
  changed where the edit did not reach: the syntax colour of words of a code block the edit left.
  `CB-231 F03 CB-232 F03 CB-284 F03 CS-503 F11 CB-286 F03 CB-291 F03 CB-306 F03 CB-290 F03 CB-304 F03 CB-305 F03 CB-114 
  F03 CB-289 F03 CS-504 F03 CB-282 F03 CB-009 F06 CB-012 F06, again`:
  quiet yes, the gdoc as last read yes. `CB-014 F06 CB-002 F15 CB-011 F05 CB-288 F03`: exit 0, 29 requests, closing
  check passed; against the model every field the same; the gdoc holds the md: yes; changed where the edit did not
  reach: the syntax colour of words of a code block the edit left. `CB-014 F06 CB-002 F15 CB-011 F05 CB-288 F03, again`:
  quiet yes, the gdoc as last read yes.
- F1 gdoc 2, FT-001 and 19 more, run A:
  `CB-009 F03 CB-012 F03 CB-014 F03 CB-011 F07 CB-293 F03 CS-002 F01 ST-003 F01 CB-013 F06 CB-134 F03 FT-001 F15 HD-001 
  F06 HD-002 F05 LI-002 F07 TL-001 F07 CS-001 F01 EM-001 F01`:
  exit 0, 88 requests, closing check passed; against the model every field the same; the gdoc holds the md: yes; changed
  where the edit did not reach: bullet glyph "-" to "\u2794"; bullet textStyle {} to {"underline": false}; the syntax
  colour of words of a code block the edit left.
  `CB-009 F03 CB-012 F03 CB-014 F03 CB-011 F07 CB-293 F03 CS-002 F01 ST-003 F01 CB-013 F06 CB-134 F03 FT-001 F15 HD-001 
  F06 HD-002 F05 LI-002 F07 TL-001 F07 CS-001 F01 EM-001 F01, again`:
  quiet yes, the gdoc as last read yes. `LK-559 F01 CB-202 F03 EM-556 F01 EN-007 F01 CB-013 F11`: exit 0, 15 requests,
  closing check passed; against the model every field the same; the gdoc holds the md: yes.
  `LK-559 F01 CB-202 F03 EM-556 F01 EN-007 F01 CB-013 F11, again`: quiet yes, the gdoc as last read yes.
- F1 gdoc 3, CB-031 and 14 more, run A:
  `CB-009 F05 CB-012 F05 CB-014 F05 CB-011 F37 CB-013 F03 CS-001 F15 FT-001 F33 LI-001 F34 HD-539 F03 LK-001 F01 ST-001 
  F01 CB-023 F22 CB-024 F22 CB-031 F12`:
  exit 0, 52 requests, closing check passed; against the model every field the same; the gdoc holds the md: yes; changed
  where the edit did not reach: bullet glyph "-" to "DECIMAL"; bullet glyph "-" to "\u25cf"; bullet textStyle {} to
  {"underline": false}; the syntax colour of words of a code block the edit left.
  `CB-009 F05 CB-012 F05 CB-014 F05 CB-011 F37 CB-013 F03 CS-001 F15 FT-001 F33 LI-001 F34 HD-539 F03 LK-001 F01 ST-001 
  F01 CB-023 F22 CB-024 F22 CB-031 F12, again`:
  quiet yes, the gdoc as last read yes. `CB-001 F38`: exit 0, 2 requests, closing check passed; against the model every
  field the same; the gdoc holds the md: yes. `CB-001 F38, again`: quiet yes, the gdoc as last read yes.
- F1 gdoc 4, EM-001 and 8 more, run A:
  `CB-009 F07 CB-012 F37 EM-001 F15 FT-001 F07 HD-001 F03 HD-003 F03 HD-005 F03 HD-560 F03`: exit 0, 24 requests,
  closing check passed; against the model every field the same; the gdoc holds the md: yes; changed where the edit did
  not reach: the syntax colour of words of a code block the edit left.
  `CB-009 F07 CB-012 F37 EM-001 F15 FT-001 F07 HD-001 F03 HD-003 F03 HD-005 F03 HD-560 F03, again`: quiet yes, the gdoc
  as last read yes. `LI-001 F37`: exit 0, 2 requests, closing check passed; against the model every field the same; the
  gdoc holds the md: yes. `LI-001 F37, again`: quiet yes, the gdoc as last read yes.
- F1 gdoc 5, LI-002 and 10 more, run A:
  `LI-002 F15 EN-002 F15 HD-578 F03 LI-015 F03 PA-002 F01 ST-001 F03 CB-001 F12 CB-029 F12 HD-515 F32 MA-001 F03`: exit
  0, 19 requests, closing check passed; against the model every field the same; the gdoc holds the md: yes; changed
  where the edit did not reach: bullet glyph "DECIMAL" to "-".
  `LI-002 F15 EN-002 F15 HD-578 F03 LI-015 F03 PA-002 F01 ST-001 F03 CB-001 F12 CB-029 F12 HD-515 F32 MA-001 F03, 
  again`:
  quiet yes, the gdoc as last read yes. `HD-001 F05`: exit 0, 2 requests, closing check passed; against the model every
  field the same; the gdoc holds the md: yes. `HD-001 F05, again`: quiet yes, the gdoc as last read yes.
- F1 gdoc 6, LK-001 and 2 more, run A: `LK-001 F15 PA-002 F07 HD-515 F41`: exit 0, 6 requests, closing check passed;
  against the model every field the same; the gdoc holds the md: yes. `LK-001 F15 PA-002 F07 HD-515 F41, again`: quiet
  yes, the gdoc as last read yes.
- F1 gdoc 7, ST-001 and 1 more, run A: `ST-001 F15 PA-002 F15`: exit 0, 5 requests, closing check passed; against the
  model every field the same; the gdoc holds the md: yes. `ST-001 F15 PA-002 F15, again`: quiet yes, the gdoc as last
  read yes.
- F1 kinds no recorded edit holds, run A: `table, break, first item, literal`: exit 0, 16 requests, closing check
  passed; against the model every field the same; the gdoc holds the md: yes; changed where the edit did not reach:
  bullet glyph "-" to "\u25cf"; bullet textStyle {} to {"underline": false}. `table, break, first item, literal, again`:
  quiet yes, the gdoc as last read yes. `beside the literal, table deleted`: exit 0, 8 requests, closing check passed;
  against the model every field the same; the gdoc holds the md: yes; changed where the edit did not reach: bullet glyph
  "-" to "DECIMAL"; bullet textStyle {} to {"underline": false}. `beside the literal, table deleted, again`: quiet yes,
  the gdoc as last read yes.
- F1 a delete before a table, run A: `before and after`: exit 0, 2 requests, closing check passed; against the model
  every field the same; the gdoc holds the md: yes. `before and after, again`: quiet yes, the gdoc as last read yes.

**F1 gdoc 1, CB-288 and 19 more** (input from cases.py, CB-288, CB-011, CB-231, CB-232, CB-284, CS-503, CB-286, CB-291,
CB-306, CB-290, CB-304, CB-305, CB-114, CB-289, CS-504, CB-282, CB-009, CB-012, CB-014, CB-002, joined by a blank line
each; the two runs agree byte for byte):

- **CB-231 F03 CB-232 F03 CB-284 F03 CS-503 F11 CB-286 F03 CB-291 F03 CB-306 F03 CB-290 F03 CB-304 F03 CB-305 F03 CB-114
  F03 CB-289 F03 CS-504 F03 CB-282 F03 CB-009 F06 CB-012 F06**: the record's md edits made together: F03 of CB-231 (add
  a line after a code line); F03 of CB-232 (add a line after a code line); F03 of CB-284 (add a line after a code line);
  F11 of CS-503 (a line after the last code span line that holds text); F03 of CB-286 (add a line after a code line);
  F03 of CB-291 (add a line after a code line); F03 of CB-306 (add a line after a code line); F03 of CB-290 (add a line
  after a code line); F03 of CB-304 (add a line after a code line); F03 of CB-305 (add a line after a code line); F03 of
  CB-114 (add a line after a code line); F03 of CB-289 (add a line after a code line); F03 of CS-504 (add a line after a
  code span line); F03 of CB-282 (add a line after a code line); F06 of CB-009 (split a code line in two); F06 of CB-012
  (split a code line in two); then `md2gdoc sync`. Exit 0; the way: requests; 309 requests in 1 batch; the closing
  check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 309 requests, a block rewrite of the paragraph from 'alpha = 1 beta = 2 gamma = 3', a block rewrite of the paragraph from 'alpha = 1', a block rewrite of the paragraph from 'alpha = 1'
  ```

  The edit made in the file:

  ```text
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + LASTADDED = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  - alpha = 1
  + alpha
  +  = 1
  - alpha = 1
  + alpha
  +  = 1
  ```

  The export:

  ```text
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  - `gamma = 3`
  + `gamma = 3` LASTADDED \= 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  - `alpha = 1`
  + `alpha = 1` ADDEDLINE \= 9
  + ADDEDLINE = 9
  - `alpha = 1`
  + `alpha = 1`  
  + ADDEDLINE \= 9
  + ADDEDLINE = 9
  - alpha = 1
  + alpha
  +  = 1
  - alpha = 1
  + alpha
  +  = 1
  ```

- **CB-231 F03 CB-232 F03 CB-284 F03 CS-503 F11 CB-286 F03 CB-291 F03 CB-306 F03 CB-290 F03 CB-304 F03 CB-305 F03 CB-114
  F03 CB-289 F03 CS-504 F03 CB-282 F03 CB-009 F06 CB-012 F06, again**: `md2gdoc sync` again at once: it must say in sync
  and send nothing. Exit 0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as 
  the
  file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **CB-014 F06 CB-002 F15 CB-011 F05 CB-288 F03**: the record's md edits made together: F06 of CB-014 (split a code line
  in two); F15 of CB-002 (join a prose line to the next line that holds text, whatever it is: a fence opener, a code
  line, a list item); F05 of CB-011 (delete a code line); F03 of CB-288 (add a line after a code line); then
  `md2gdoc sync`. Exit 0; the way: requests; 29 requests in 1 batch; the closing check: passed; the gdoc reads as the
  file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 29 requests, a block rewrite of the paragraph from 'Para before the block.', a block rewrite of the paragraph from 'Para after the block.'
  ```

  The edit made in the file:

  ````text
  + ADDEDLINE = 9
  - alpha = 1
  - alpha = 1
  + alpha
  +  = 1
  - Para before the block.
  - 
  - ```
  + Para before the block.```
  ````

  The export:

  ````text
  + ADDEDLINE = 9
  - alpha = 1
  - alpha = 1
  + alpha
  +  = 1
  - Para before the block.
  + Para before the block.\`\`\` alpha \= 1 beta \= 2 gamma \= 3
  - ```
  - alpha = 1
  - beta = 2
  - gamma = 3
  + ```
  + 
  + 
  ````

- **CB-014 F06 CB-002 F15 CB-011 F05 CB-288 F03, again**: `md2gdoc sync` again at once: it must say in sync and send
  nothing. Exit 0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file
  after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


**F1 gdoc 2, FT-001 and 19 more** (input from cases.py, FT-001, CB-009, CB-012, CB-014, CB-011, CB-293, CS-002, ST-003,
CB-013, CB-134, HD-001, HD-002, LI-002, TL-001, CS-001, EM-001, LK-559, CB-202, EM-556, EN-007, joined by a blank line
each; the two runs agree byte for byte):

- **CB-009 F03 CB-012 F03 CB-014 F03 CB-011 F07 CB-293 F03 CS-002 F01 ST-003 F01 CB-013 F06 CB-134 F03 FT-001 F15 HD-001
  F06 HD-002 F05 LI-002 F07 TL-001 F07 CS-001 F01 EM-001 F01**: the record's md edits made together: F03 of CB-009 (add
  a line after a code line); F03 of CB-012 (add a line after a code line); F03 of CB-014 (add a line after a code line);
  F07 of CB-011 (join a code line to the next line, which holds text and is no fence line); F03 of CB-293 (add a line
  after a code line); F01 of CS-002 (change a word); F01 of ST-003 (change a word); F06 of CB-013 (split a code line in
  two); F03 of CB-134 (add a line after a code line); F15 of FT-001 (join a prose line to the next line that holds text,
  whatever it is: a fence opener, a code line, a list item); F06 of HD-001 (split a heading line in two); F05 of HD-002
  (delete a heading line); F07 of LI-002 (join a list item line to the next line, which holds text and is no fence
  line); F07 of TL-001 (join a task item line to the next line, which holds text and is no fence line); F01 of CS-001
  (change a word); F01 of EM-001 (change a word); then `md2gdoc sync`. Exit 0; the way: requests; 88 requests in 1
  batch; the closing check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 88 requests, a block rewrite of the run of 3 units from 'Para before the block.', a block rewrite of the paragraph from 'A line with alpha`tick and two``ticks in', a block rewrite of the paragraph from 'A line with alpha bold struck and bold s', a block rewrite of the heading from 'Alpha heading here', a block rewrite of the heading from 'Alpha heading here', a block rewrite of the list of 3 items from 'Alpha item one', a block rewrite of the list of 3 items from 'Alpha task one', a block rewrite of the paragraph from 'A line with alpha code in it.', a block rewrite of the paragraph from 'A line with alpha bold and beta italic w'
  ```

  The edit made in the file:

  ````text
  - Para before the block.
  - 
  - - Alpha item one
  + Para before the block.- Alpha item one
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  - alpha = 1
  - beta = 2  
  + alpha = 1beta = 2  
  + ADDEDLINE = 9
  - A line with `` alpha`tick `` and ``` two``ticks ``` in it.
  + A line with `` CHANGED`tick `` and ``` two``ticks ``` in it.
  - A line with ~~alpha **bold** struck~~ and **bold ~~struck~~ bold** words.
  + A line with ~~CHANGED **bold** struck~~ and **bold ~~struck~~ bold** words.
  - alpha = 1
  + alpha
  +  = 1
  +       ADDEDLINE = 9
  - ## Alpha heading here
  + ## Alpha
  +  heading here
  - Alpha heading here
  - 1. Alpha item one
  - 2. Beta item two
  + 1. Alpha item one2. Beta item two
  - - [ ] Alpha task one
  - - [x] Beta task two
  + - [ ] Alpha task one- [x] Beta task two
  - A line with `alpha code` in it.
  + A line with `CHANGED code` in it.
  - A line with **alpha bold** and *beta italic* words.
  + A line with **CHANGED bold** and *beta italic* words.
  ````

  The export:

  ````text
  - Para before the block.
  + Para before the block.- Alpha item one
  - - Alpha item one  
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  + ADDEDLINE = 9
  - alpha = 1
  - beta = 2  
  + alpha = 1beta = 2  
  + ADDEDLINE = 9
  - A line with ``alpha`tick`` and ```two``ticks``` in it.
  + A line with ``CHANGED`tick`` and ```two``ticks``` in it.
  - A line with ~~alpha **bold** struck~~ and **bold ~~struck~~ bold** words.
  + A line with ~~CHANGED **bold** struck~~ and **bold ~~struck~~ bold** words.
  - alpha = 1
  + alpha
  +  = 1
  +     ADDEDLINE = 9
  - ## **Alpha heading here**
  + ## **Alpha**
  + 
  + heading here
  - # **Alpha heading here**
  + \==================
  - 1. Alpha item one  
  - 2. Beta item two  
  - 3. Gamma item three
  + 1. Alpha item one2. Beta item two  
  + 2. Gamma item three
  - - [ ] Alpha task one  
  - - [x] Beta task two  
  + - [ ] Alpha task one- \[x\] Beta task two  
  - A line with `alpha code` in it.
  + A line with `CHANGED code` in it.
  - A line with **alpha bold** and *beta italic* words.
  + A line with **CHANGED bold** and *beta italic* words.
  ````

- **CB-009 F03 CB-012 F03 CB-014 F03 CB-011 F07 CB-293 F03 CS-002 F01 ST-003 F01 CB-013 F06 CB-134 F03 FT-001 F15 HD-001
  F06 HD-002 F05 LI-002 F07 TL-001 F07 CS-001 F01 EM-001 F01, again**: `md2gdoc sync` again at once: it must say in sync
  and send nothing. Exit 0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as 
  the
  file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **LK-559 F01 CB-202 F03 EM-556 F01 EN-007 F01 CB-013 F11**: the record's md edits made together: F01 of LK-559 (change
  a word); F03 of CB-202 (add a line after a code line); F01 of EM-556 (change a word); F01 of EN-007 (change a word);
  F11 of CB-013 (a line after the last code line that holds text); then `md2gdoc sync`. Exit 0; the way: requests; 15
  requests in 1 batch; the closing check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 15 requests, a block rewrite of the paragraph from 'A line with alpha ref and beta ref in it', a block rewrite of the paragraph from 'A line with alpha bold wrapped here in i', a block rewrite of the paragraph from 'A back\\slash before a letter, two \\ of t'
  ```

  The edit made in the file:

  ```text
  + LASTADDED = 9
  - A line with [alpha ref][r1] and [beta ref][r2] in it.
  + A line with [CHANGED ref][r1] and [beta ref][r2] in it.
  +     ADDEDLINE = 9
  - A line with **alpha bold
  + A line with **CHANGED bold
  - A back\slash before a letter, two \\ of them, \\*not escaped star\\*, and one at the end\
  + A back\slash before a CHANGED, two \\ of them, \\*not escaped star\\*, and one at the end\
  ```

  The export:

  ```text
  + LASTADDED = 9
  - A line with [alpha ref](https://example.com/page-one) and [beta ref](https://example.com/page-two) in it.
  + A line with [CHANGED ref](https://example.com/page-one) and [beta ref](https://example.com/page-two) in it.
  +     ADDEDLINE = 9
  - A line with **alpha bold wrapped here** in it.
  + A line with **CHANGED bold wrapped here** in it.
  - A back\\slash before a letter, two \\ of them, \\*not escaped star\\*, and one at the end  
  + A back\\slash before a CHANGED, two \\ of them, \\*not escaped star\\*, and one at the end  
  ```

- **LK-559 F01 CB-202 F03 EM-556 F01 EN-007 F01 CB-013 F11, again**: `md2gdoc sync` again at once: it must say in sync
  and send nothing. Exit 0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as 
  the
  file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


**F1 gdoc 3, CB-031 and 14 more** (input from cases.py, CB-031, CB-024, CS-001, CB-009, CB-012, CB-014, CB-011, CB-013,
FT-001, LI-001, HD-539, LK-001, ST-001, CB-001, CB-023, joined by a blank line each; the two runs agree byte for byte):

- **CB-009 F05 CB-012 F05 CB-014 F05 CB-011 F37 CB-013 F03 CS-001 F15 FT-001 F33 LI-001 F34 HD-539 F03 LK-001 F01 ST-001
  F01 CB-023 F22 CB-024 F22 CB-031 F12**: the record's md edits made together: F05 of CB-009 (delete a code line); F05
  of CB-012 (delete a code line); F05 of CB-014 (delete a code line); F37 of CB-011 (a code line and the line after it
  change places); F03 of CB-013 (add a line after a code line); F15 of CS-001 (join a prose line to the next line that
  holds text, whatever it is: a fence opener, a code line, a list item); F33 of FT-001 (a bullet item made an ordered
  item); F34 of LI-001 (a bullet's marker changed from - to *); F03 of HD-539 (add a line after a heading line); F01 of
  LK-001 (change a word); F01 of ST-001 (change a word); F22 of CB-023 (delete a whole fenced block, its fence lines
  included); F22 of CB-024 (delete a whole fenced block, its fence lines included); F12 of CB-031 (delete a prose line);
  then `md2gdoc sync`. Exit 0; the way: requests; 52 requests in 1 batch; the closing check: passed; the gdoc reads as
  the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 52 requests, a block rewrite of the code block from 'alpha = 1', a block rewrite of the run of 2 units from 'Para before the block.', a block rewrite of the list of 2 items from 'Alpha item one', a block rewrite of the list of 3 items from 'Alpha item one', a block rewrite of the new paragraph from 'ADDEDLINE = 9', a block rewrite of the paragraph from 'A line with alpha link in it.', a block rewrite of the paragraph from 'A line with alpha struck words.', a block rewrite of the run of 3 units from 'Para before the block.'
  ```

  The edit made in the file:

  ````text
  - Para before the block.
  - 
  - ```python
  - alpha = 1
  - beta = 2
  - ```
  - Para before the block.
  - 
  - A line with `alpha code` in it.
  + Para before the block.A line with `alpha code` in it.
  - alpha = 1
  - alpha = 1
  - alpha = 1
  + beta = 2  
  - beta = 2  
  + ADDEDLINE = 9
  - - Alpha item one
  + 1. Alpha item one
  - - Alpha item one
  + * Alpha item one
  + ADDEDLINE = 9
  - A line with [alpha link](https://example.com/page-one) in it.
  + A line with [CHANGED link](https://example.com/page-one) in it.
  - A line with ~~alpha struck~~ words.
  + A line with ~~CHANGED struck~~ words.
  - ```python
  - alpha = 1
  - beta = 2
  - gamma = 3
  - ```
  ````

  The export:

  ````text
  - Para before the block.
  - 
  - ```py
  - alpha = 1
  - beta = 2
  - ```
  - 
  - Para before the block.
  - 
  - A line with `alpha code` in it.
  + Para before the block.A line with `alpha code` in it.
  - alpha = 1
  - alpha = 1
  - alpha = 1
  + beta = 2  
  - beta = 2  
  + ADDEDLINE = 9
  - - Alpha item one  
  + 1. Alpha item one  
  - - Alpha item one  
  + * Alpha item one  
  + ADDEDLINE \= 9
  + 
  - A line with [alpha link](https://example.com/page-one) in it.
  + A line with [CHANGED link](https://example.com/page-one) in it.
  - A line with ~~alpha struck~~ words.
  + A line with ~~CHANGED struck~~ words.
  - Para before the block.
  - 
  - ```py
  - alpha = 1
  - beta = 2
  - gamma = 3
  - ```
  - 
  - Para after the block.
  + Para before the block. Para after the block.
  ````

- **CB-009 F05 CB-012 F05 CB-014 F05 CB-011 F37 CB-013 F03 CS-001 F15 FT-001 F33 LI-001 F34 HD-539 F03 LK-001 F01 ST-001
  F01 CB-023 F22 CB-024 F22 CB-031 F12, again**: `md2gdoc sync` again at once: it must say in sync and send nothing.
  Exit 0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes;
  quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **CB-001 F38**: the record's md edits made together: F38 of CB-001 (the prose paragraph moved to the end of the
  content); then `md2gdoc sync`. Exit 0; the way: requests; 2 requests in 1 batch; the closing check: passed; the gdoc
  reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - Para before the block.
  - 
  + 
  + Para before the block.
  ```

  The export:

  ```text
  - Para before the block.
  - 
  + Para before the block.
  + 
  ```

- **CB-001 F38, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing
  written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


**F1 gdoc 4, EM-001 and 8 more** (input from cases.py, EM-001, CB-009, CB-012, FT-001, LI-001, HD-001, HD-003, HD-005,
HD-560, joined by a blank line each; the two runs agree byte for byte):

- **CB-009 F07 CB-012 F37 EM-001 F15 FT-001 F07 HD-001 F03 HD-003 F03 HD-005 F03 HD-560 F03**: the record's md edits
  made together: F07 of CB-009 (join a code line to the next line, which holds text and is no fence line); F37 of CB-012
  (a code line and the line after it change places); F15 of EM-001 (join a prose line to the next line that holds text,
  whatever it is: a fence opener, a code line, a list item); F07 of FT-001 (join a list item line to the next line,
  which holds text and is no fence line); F03 of HD-001 (add a line after a heading line); F03 of HD-003 (add a line
  after a heading line); F03 of HD-005 (add a line after a heading line); F03 of HD-560 (add a line after a heading
  line); then `md2gdoc sync`. Exit 0; the way: requests; 24 requests in 1 batch; the closing check: passed; the gdoc
  reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 24 requests, a block rewrite of the run of 2 units from 'Para before the block.', a block rewrite of the list of 2 items from 'Alpha item one', a block rewrite of the new paragraph from 'ADDEDLINE = 9'
  ```

  The edit made in the file:

  ```text
  - Para before the block.
  - 
  - A line with **alpha bold** and *beta italic* words.
  + Para before the block.A line with **alpha bold** and *beta italic* words.
  - alpha = 1
  - # not a heading *star* _under_ [link](url) `tick`
  + alpha = 1# not a heading *star* _under_ [link](url) `tick`
  + 	beta = 2
  - 	beta = 2
  - - Alpha item one
  - - Gamma item three
  + - Alpha item one- Gamma item three
  + ## ADDEDLINE heading
  + ### ADDEDLINE heading
  + ## ADDEDLINE heading
  + ADDEDLINE = 9
  ```

  The export:

  ```text
  - Para before the block.
  - 
  - A line with **alpha bold** and *beta italic* words.
  + Para before the block.A line with **alpha bold** and *beta italic* words.
  - alpha = 1
  - # not a heading *star* _under_ [link](url) `tick`
  + alpha = 1# not a heading *star* _under_ [link](url) `tick`
  + 	beta = 2
  - 	beta = 2
  - - Alpha item one  
  - - Gamma item three
  + - Alpha item one- Gamma item three
  + ## **ADDEDLINE heading**
  + 
  + 
  + ### **ADDEDLINE heading**
  + ## **ADDEDLINE heading**
  + 
  + 
  + ADDEDLINE \= 9
  ```

- **CB-009 F07 CB-012 F37 EM-001 F15 FT-001 F07 HD-001 F03 HD-003 F03 HD-005 F03 HD-560 F03, again**: `md2gdoc sync`
  again at once: it must say in sync and send nothing. Exit 0; the way: nothing written; the closing check: not run: no
  requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **LI-001 F37**: the record's md edits made together: F37 of LI-001 (a list item line and the line after it change
  places); then `md2gdoc sync`. Exit 0; the way: requests; 2 requests in 1 batch; the closing check: passed; the gdoc
  reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests, a block rewrite of the list of 3 items from 'Alpha item one'
  ```

  The edit made in the file:

  ```text
  + - Beta item two
  - - Beta item two
  ```

  The export:

  ```text
  + - Beta item two  
  - - Beta item two  
  ```

- **LI-001 F37, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing
  written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


**F1 gdoc 5, LI-002 and 10 more** (input from cases.py, LI-002, EN-002, HD-001, HD-578, LI-015, PA-002, ST-001, CB-001,
CB-029, HD-515, MA-001, joined by a blank line each; the two runs agree byte for byte):

- **LI-002 F15 EN-002 F15 HD-578 F03 LI-015 F03 PA-002 F01 ST-001 F03 CB-001 F12 CB-029 F12 HD-515 F32 MA-001 F03**: the
  record's md edits made together: F15 of LI-002 (join a prose line to the next line that holds text, whatever it is: a
  fence opener, a code line, a list item); F15 of EN-002 (join a prose line to the next line that holds text, whatever
  it is: a fence opener, a code line, a list item); F03 of HD-578 (add a line after a heading line); F03 of LI-015 (add
  a line after a list item line); F01 of PA-002 (change a word); F03 of ST-001 (add a line after a strikethrough line);
  F12 of CB-001 (delete a prose line); F12 of CB-029 (delete a prose line); F32 of HD-515 (a heading's level changed:
  one more number sign); F03 of MA-001 (add a line after a math line); then `md2gdoc sync`. Exit 0; the way: requests;
  19 requests in 1 batch; the closing check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 19 requests, a block rewrite of the run of 4 units from 'Para before the block.', a block rewrite of the new paragraph from 'ADDEDLINE = 9', a block rewrite of the list of 2 items from 'Alpha item one continues with no indent', a block rewrite of the paragraph from 'Alpha line one beta line two'
  ```

  The edit made in the file:

  ```text
  - Para before the block.
  - 
  - 1. Alpha item one
  + Para before the block.1. Alpha item one
  - Para before the block.
  - 
  - A line with alpha \*star\* \_under\_ \# \[x\] \\ \` end.
  + Para before the block.A line with alpha \*star\* \_under\_ \# \[x\] \\ \` end.
  + ADDEDLINE = 9
  + - ADDEDLINE item
  - Alpha line one  
  + CHANGED line one  
  + ADDEDLINE ~~more~~
  - 
  - Para before the block.
  - Para after the block.
  - 
  - ## Beta section
  + ### Beta section
  + ADDEDLINE $x^2$
  ```

  The export:

  ```text
  - Para before the block.
  - 
  - 1. Alpha item one  
  - 2. Beta item two  
  - 3. Gamma item three
  + Para before the block.1. Alpha item one 2\. Beta item two 3\. Gamma item three
  - Para before the block.
  - 
  - A line with alpha \*star\* \_under\_ \# \[x\] \\ \` end.
  + Para before the block.A line with alpha \*star\* \_under\_ \# \[x\] \\ \` end.
  + ADDEDLINE \= 9
  + 
  - - Alpha item one continues with no indent  
  + - Alpha item one  
  + - ADDEDLINE item continues with no indent  
  - Alpha line one  
  + CHANGED line one  
  - A line with ~~alpha struck~~ words.
  + A line with ~~alpha struck~~ words. ADDEDLINE ~~more~~
  - 
  - Para before the block.
  - Para after the block.
  - 
  - ## **Beta section**
  + ### **Beta section**
  - A line with \$\\sqrt{3x-1}+(1+x)^2\$ alpha math in it.
  + A line with \$\\sqrt{3x-1}+(1+x)^2\$ alpha math in it. ADDEDLINE \$x^2\$
  ```

- **LI-002 F15 EN-002 F15 HD-578 F03 LI-015 F03 PA-002 F01 ST-001 F03 CB-001 F12 CB-029 F12 HD-515 F32 MA-001 F03,
  again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing written; the
  closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **HD-001 F05**: the record's md edits made together: F05 of HD-001 (delete a heading line); then `md2gdoc sync`. Exit
  0; the way: requests; 2 requests in 1 batch; the closing check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests, a block rewrite of the heading from 'Alpha heading here'
  ```

  The edit made in the file:

  ```text
  - ## Alpha heading here
  ```

  The export:

  ```text
  - 
  - ## **Alpha heading here**
  ```

- **HD-001 F05, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing
  written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


**F1 gdoc 6, LK-001 and 2 more** (input from cases.py, LK-001, PA-002, HD-515, joined by a blank line each; the two runs
agree byte for byte):

- **LK-001 F15 PA-002 F07 HD-515 F41**: the record's md edits made together: F15 of LK-001 (join a prose line to the
  next line that holds text, whatever it is: a fence opener, a code line, a list item); F07 of PA-002 (join a paragraph
  line to the next line, which holds text and is no fence line); F41 of HD-515 (delete everything); then `md2gdoc sync`.
  Exit 0; the way: requests; 6 requests in 1 batch; the closing check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 6 requests, a block rewrite of the run of 2 units from 'Para before the block.', a block rewrite of the paragraph from 'Alpha line one beta line two', a block rewrite of the run of 4 units from 'Alpha title here'
  ```

  The edit made in the file:

  ```text
  - Para before the block.
  - 
  - A line with [alpha link](https://example.com/page-one) in it.
  + Para before the block.A line with [alpha link](https://example.com/page-one) in it.
  - Alpha line one  
  - beta line two
  + Alpha line one  beta line two
  - # Alpha title here
  - Para before the block.
  - ## Beta section
  - 
  - Para after the block.
  - 
  ```

  The export:

  ```text
  - Para before the block.
  - 
  - A line with [alpha link](https://example.com/page-one) in it.
  + Para before the block.A line with [alpha link](https://example.com/page-one) in it.
  - Alpha line one  
  - beta line two
  + Alpha line one  beta line two
  - Para after the block.
  + Para after the block.  
  - # **Alpha title here**
  - 
  - Para before the block.
  - 
  - ## **Beta section**
  - 
  - Para after the block.
  ```

- **LK-001 F15 PA-002 F07 HD-515 F41, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit
  0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes;
  quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


**F1 gdoc 7, ST-001 and 1 more** (input from cases.py, ST-001, PA-002, joined by a blank line each; the two runs agree
byte for byte):

- **ST-001 F15 PA-002 F15**: the record's md edits made together: F15 of ST-001 (join a prose line to the next line that
  holds text, whatever it is: a fence opener, a code line, a list item); F15 of PA-002 (join a prose line to the next
  line that holds text, whatever it is: a fence opener, a code line, a list item); then `md2gdoc sync`. Exit 0; the way:
  requests; 5 requests in 1 batch; the closing check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 5 requests, a block rewrite of the run of 2 units from 'Para before the block.', a block rewrite of the run of 2 units from 'Para before the block.'
  ```

  The edit made in the file:

  ```text
  - Para before the block.
  - 
  - A line with ~~alpha struck~~ words.
  + Para before the block.A line with ~~alpha struck~~ words.
  - Para before the block.
  - 
  - Alpha line one  
  + Para before the block.Alpha line one  
  ```

  The export:

  ```text
  - Para before the block.
  - 
  - A line with ~~alpha struck~~ words.
  + Para before the block.A line with ~~alpha struck~~ words.
  - Para before the block.
  - 
  - Alpha line one  
  + Para before the block.Alpha line one  
  ```

- **ST-001 F15 PA-002 F15, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way:
  nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


**F1 kinds no recorded edit holds** (input from live.py; the two runs agree byte for byte):

- **table, break, first item, literal**: a table put in between two paragraphs, a hard break in one, a word changed in a
  paragraph of two code spans, a list's first item made `*`, and a code block put in after a paragraph; then
  `md2gdoc sync`. Exit 0; the way: requests; 16 requests in 1 batch; the closing check: passed; the gdoc reads as the
  file after: no.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 16 requests, a block rewrite of the new table of 2 rows from 'Name|Two words|', a block rewrite of the list of 3 items from 'Gamma item one', a block rewrite of the paragraph from 'Iota para words.'
  ```

  The edit made in the file:

  ````text
  + 
  + | Name | Two words |
  + | --- | --- |
  + | c d | **e f** |
  - - Gamma item one
  + * Gamma item one
  - Iota para words.
  + Iota para\
  + words.
  - The `kappa` line
  + One `kappa` line
  + ```python
  + qq = 1
  + ```
  + 
  ````

  The export:

  ```text
  + 
  + | Name | Two words |
  + | :---- | :---- |
  + | c d | **e f** |
  - - Gamma item one  
  + * Gamma item one  
  - Iota para words.
  + Iota para  
  + words.
  - The `kappa` line and `lambda` too.
  + One `kappa` line and `lambda` too.
  - Tau para words.
  + Tau para words.  
  + \`\`\`python  
  + qq \= 1  
  + \`\`\`
  ```

- **table, break, first item, literal, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit
  0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: no; 
  quiet:
  yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **beside the literal, table deleted**: a word of the literal's line and of its paragraph changed, a list's first item
  made `1.`, and the table deleted; then `md2gdoc sync`. Exit 0; the way: requests; 8 requests in 1 batch; the closing
  check: passed; the gdoc reads as the file after: no.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 8 requests, a block rewrite of the table of 2 rows from 'Name|Two words|', a block rewrite of the list of 2 items from 'Phi item one'
  ```

  The edit made in the file:

  ```text
  - 
  - | Name | Two words |
  - | --- | --- |
  - | c d | **e f** |
  - Tau para words.
  + Tau para there.
  - qq = 1
  + qq = 2
  - - Phi item one
  + 1. Phi item one
  ```

  The export:

  ```text
  - 
  - | Name | Two words |
  - | :---- | :---- |
  - | c d | **e f** |
  - Tau para words.  
  + Tau para there.  
  - qq \= 1  
  + qq \= 2  
  - - Phi item one  
  + 1. Phi item one  
  ```

- **beside the literal, table deleted, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit
  0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: no; 
  quiet:
  yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


**F1 a delete before a table** (input from live.py; the two runs agree byte for byte):

- **before and after**: the gdoc's first paragraph, before a table, and the one after the table deleted; then
  `md2gdoc sync`. Exit 0; the way: requests; 2 requests in 1 batch; the closing check: passed; the gdoc reads as the 
  file
  after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests, a block rewrite of the paragraph from 'Alpha para words.'
  ```

  The edit made in the file:

  ```text
  - Alpha para words.
  - 
  - 
  - Beta para words.
  ```

  The export:

  ```text
  - Alpha para words.
  + 
  - Beta para words.
  - 
  ```

- **before and after, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way:
  nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


## F2: an edit of a gdoc a person formatted by hand

Asked: Whether an md edit synced to a gdoc whose words and paragraphs a person formatted leaves every formatting field
the model says: beside the formatting, over a coloured word, a new paragraph and item in a gdoc of one formatting, a
block rewritten beside a formatted paragraph; and whether a refusal leaves the gdoc, the md and the state file as they
were.

Measured: 4 measurements, each on two gdocs; the two runs agree in all 4. The file is [item-F2.json](item-F2.json).

Gathered from the file:

- F2 words and paragraphs formatted by hand, run A: `formatting`: applied. `beside it, over a colour`: exit 0, 6
  requests, closing check passed; against the model every field the same; the gdoc holds the md: yes.
  `beside it, over a colour, again`: quiet yes, the gdoc as last read yes. `blocks beside it`: exit 0, 7 requests,
  closing check passed; against the model every field the same; the gdoc holds the md: yes. `blocks beside it, again`:
  quiet yes, the gdoc as last read yes. `new after centred`: exit 0, 3 requests, closing check passed; against the model
  every field the same; the gdoc holds the md: yes. `new after centred, again`: quiet yes, the gdoc as last read yes.
  `break in sized`: exit 3, nothing sent, the md and the state file as they were. `break in sized, again`: quiet yes,
  the gdoc as last read yes. `break in highlighted`: exit 3, nothing sent, the md and the state file as they were.
  `break in highlighted, again`: quiet yes, the gdoc as last read yes. `centred moved`: exit 3, nothing sent, the md and
  the state file as they were. `centred moved, again`: quiet yes, the gdoc as last read yes. `formatted one deleted`:
  exit 0, 2 requests, closing check passed; against the model every field the same; the gdoc holds the md: yes.
  `formatted one deleted, again`: quiet yes, the gdoc as last read yes.
- F2 a gdoc of one font, run A: `formatting`: applied. `new texts`: exit 0, 3 requests, closing check passed; against
  the model every field the same; the gdoc holds the md: yes. `new texts, again`: quiet yes, the gdoc as last read yes.
  `heading and last`: exit 0, 5 requests, closing check passed; against the model every field the same; the gdoc holds
  the md: yes. `heading and last, again`: quiet yes, the gdoc as last read yes. `heading's first word`: exit 3, nothing
  sent, the md and the state file as they were. `heading's first word, again`: quiet yes, the gdoc as last read yes.
  `line after a break`: exit 3, nothing sent, the md and the state file as they were. `line after a break, again`: quiet
  yes, the gdoc as last read yes.
- F2 a gdoc of a font, a size, a colour, a line spacing, centred, run A: `formatting`: applied. `new texts`: exit 0, 3
  requests, closing check passed; against the model every field the same; the gdoc holds the md: yes.
  `new texts, again`: quiet yes, the gdoc as last read yes. `heading and last`: exit 0, 5 requests, closing check
  passed; against the model every field the same; the gdoc holds the md: yes. `heading and last, again`: quiet yes, the
  gdoc as last read yes. `heading's first word`: exit 3, nothing sent, the md and the state file as they were.
  `heading's first word, again`: quiet yes, the gdoc as last read yes.
- F2 words formatted in a heading, a table, code and items, run A: `formatting`: applied. `beside each`: exit 0, 11
  requests, closing check passed; against the model every field the same; the gdoc holds the md: yes.
  `beside each, again`: quiet yes, the gdoc as last read yes.

**F2 words and paragraphs formatted by hand** (input from live.py; the two runs agree byte for byte):

- **formatting**: standing for a person's formatting in the editor, by gdocs API requests, one batch: `beta` 
highlighted,
  `zeta eta` in Georgia, `theta` and `sigma` red, `Sized words` 18 PT, `Item two` highlighted, a paragraph centred and
  one at line spacing 200. Applied.
- **beside it, over a colour**: a word changed after the highlighted one, a word put in right after the phrase in
  another font, the red word replaced, and a word put in the centred and in the spaced paragraph; then `md2gdoc sync`.
  Exit 0; the way: requests; 6 requests in 1 batch; the closing check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 6 requests
  ```

  The edit made in the file:

  ```text
  - Alpha beta gamma delta words.
  + Alpha beta gamut delta words.
  - Epsilon zeta eta theta words.
  + Epsilon zeta eta new omega words.
  - Centred line of words here.
  + Centred line of some words here.
  - Spaced paragraph of plain text.
  + Spaced paragraph of some plain text.
  ```

  The export:

  ```text
  - Alpha beta gamma delta words.
  + Alpha beta gamut delta words.
  - Epsilon zeta eta theta words.
  + Epsilon zeta eta new omega words.
  - Centred line of words here.
  + Centred line of some words here.
  - Spaced paragraph of plain text.
  + Spaced paragraph of some plain text.
  ```

- **beside it, over a colour, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the
  way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **blocks beside it**: the second line of the paragraph after the centred one changed, two items after the highlighted
  one exchanged, and a red word replaced with the line after it; then `md2gdoc sync`. Exit 0; the way: requests; 7
  requests in 1 batch; the closing check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 7 requests, a block rewrite of the paragraph from 'Iota kappa lambda words second line of i', a block rewrite of the paragraph from 'Rho sigma tau words last line of it.'
  ```

  The edit made in the file:

  ```text
  - second line of it.
  + second line of this.
  + - Item four here
  - - Item four here
  - Rho sigma tau words  
  - last line of it.
  + Rho sagma tau words  
  + final line of it.
  ```

  The export:

  ```text
  - second line of it.
  + second line of this.
  - - Item three here  
  - - Item four here
  + - Item four here  
  + - Item three here
  - Rho sigma tau words  
  - last line of it.
  + Rho sagma tau words  
  + final line of it.
  ```

- **blocks beside it, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way:
  nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **new after centred**: the highlighted word corrected, and a paragraph put in after the centred one; then
  `md2gdoc sync`. Exit 0; the way: requests; 3 requests in 1 batch; the closing check: passed; the gdoc reads as the 
  file
  after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 3 requests, a block rewrite of the new paragraph from 'New one after it.'
  ```

  The edit made in the file:

  ```text
  - Alpha beta gamut delta words.
  + Alpha betta gamut delta words.
  + 
  + New one after it.
  ```

  The export:

  ```text
  - Alpha beta gamut delta words.
  + Alpha betta gamut delta words.
  + 
  + New one after it.
  ```

- **new after centred, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way:
  nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **break in sized**: a hard break put in the paragraph of the larger words; then `md2gdoc sync`, which should refuse.
  Exit 3; the way: exit 3 (sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's
  other content. The block it is in, the paragraph from 'Sized words stand in this one.', could not be rewritten either:
  the write would lose formatting set in the gdoc, which no request is proven to put back the); the closing check: not
  run: no requests sent; the gdoc reads as the file after: no.

  What md2gdoc printed:

  ```text
  sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's other content. The block it 
      is in, the paragraph from 'Sized words stand in this one.', could not be rewritten either: the write would lose 
      formatting set in the gdoc, which no request is proven to put back there ('Sized': a font size). Nothing was 
      written and case.md.gdoc.json is as it was; `md2gdoc sync --replace case.md` writes the whole md to the gdoc 
      instead, its comments carried. Not in place: hole W8: a hard break in a unit
  ```

  The edit made in the file:

  ```text
  - Sized words stand in this one.
  + Sized words stand  
  + in this one.
  ```

- **break in sized, again**: `md2gdoc sync` again at once, the md put back: it must say in sync and send nothing. Exit
  0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes;
  quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  - Sized words stand  
  - in this one.
  + Sized words stand in this one.
  ```

- **break in highlighted**: a hard break put in the paragraph of the highlighted word; then `md2gdoc sync`, which should
  refuse. Exit 3; the way: exit 3 (sync refused: md2gdoc cannot yet write this change to the gdoc without risking the
  gdoc's other content. The block it is in, the paragraph from 'Alpha betta gamut delta words.', could not be rewritten
  either: the write would lose formatting set in the gdoc, which no request is proven to put back the); the closing
  check: not run: no requests sent; the gdoc reads as the file after: no.

  What md2gdoc printed:

  ```text
  sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's other content. The block it 
      is in, the paragraph from 'Alpha betta gamut delta words.', could not be rewritten either: the write would lose 
      formatting set in the gdoc, which no request is proven to put back there ('betta': a highlight). Nothing was 
      written and case.md.gdoc.json is as it was; `md2gdoc sync --replace case.md` writes the whole md to the gdoc 
      instead, its comments carried. Not in place: hole W8: a hard break in a unit
  ```

  The edit made in the file:

  ```text
  - Alpha betta gamut delta words.
  + Alpha betta gamut  
  + delta words.
  ```

- **break in highlighted, again**: `md2gdoc sync` again at once, the md put back: it must say in sync and send nothing.
  Exit 0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes;
  quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  - Alpha betta gamut  
  - delta words.
  + Alpha betta gamut delta words.
  ```

- **centred moved**: the centred paragraph moved to the md's end; then `md2gdoc sync`, which should refuse. Exit 3; the
  way: exit 3 (sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's other content.
  The block it is in, the paragraph from 'Centred line of some words here.', could not be rewritten either: its rewrite
  needs a request md2gdoc has not yet seen Google apply in that place. Nothing ); the closing check: not run: no
  requests sent; the gdoc reads as the file after: no.

  What md2gdoc printed:

  ```text
  sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's other content. The block it 
      is in, the paragraph from 'Centred line of some words here.', could not be rewritten either: its rewrite needs a 
      request md2gdoc has not yet seen Google apply in that place. Nothing was written and case.md.gdoc.json is as it 
      was; `md2gdoc sync --replace case.md` writes the whole md to the gdoc instead, its comments carried. Not in place:
       formatting set in the gdoc that the write would lose ('Centred': alignment set on its paragraph)
  ```

  The edit made in the file:

  ```text
  - 
  - Centred line of some words here.
  + Centred line of some words here.
  + 
  ```

- **centred moved, again**: `md2gdoc sync` again at once, the md put back: it must say in sync and send nothing. Exit 0;
  the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet:
  yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  + 
  + Centred line of some words here.
  - Centred line of some words here.
  - 
  ```

- **formatted one deleted**: the paragraph of the highlighted word deleted, and a word put in after the larger ones;
  then `md2gdoc sync`. Exit 0; the way: requests; 2 requests in 1 batch; the closing check: passed; the gdoc reads as 
  the
  file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 2 requests
  ```

  The edit made in the file:

  ```text
  - 
  - Alpha betta gamut delta words.
  - Sized words stand in this one.
  + Sized words all stand in this one.
  ```

  The export:

  ```text
  - 
  - Alpha betta gamut delta words.
  - Sized words stand in this one.
  + Sized words all stand in this one.
  ```

- **formatted one deleted, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way:
  nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


**F2 a gdoc of one font** (input from live.py; the two runs agree byte for byte):

- **formatting**: standing for a person's formatting in the editor, by gdocs API requests, one batch: all its text in
  Georgia. Applied.

  The export:

  ```text
  - ## **Scope of the work**
  + ## Scope of the work
  ```

- **new texts**: a paragraph put in, an item put in and a word put in the heading; then `md2gdoc sync`. Exit 0; the way:
  requests; 3 requests in 1 batch; the closing check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 3 requests
  ```

  The edit made in the file:

  ```text
  - ## Scope of the work
  + ## Scope of all the work
  + New words stand here.
  + 
  + - new thing
  ```

  The export:

  ```text
  - ## Scope of the work
  + ## Scope of all the work
  + New words stand here.
  + 
  + - new thing  
  ```

- **new texts, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing
  written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **heading and last**: a heading put in, an item put last, a word put in a paragraph, and a paragraph put in at the
  gdoc's end; then `md2gdoc sync`. Exit 0; the way: requests; 5 requests in 1 batch; the closing check: passed; the gdoc
  reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 5 requests
  ```

  The edit made in the file:

  ```text
  - We ship on Friday morning.
  + We all ship on Friday morning.
  + 
  + ## Added heading
  + - last thing
  + Last words here.
  + 
  ```

  The export:

  ```text
  - We ship on Friday morning.
  + We all ship on Friday morning.
  + 
  + ## **Added heading**
  - - three things
  + - three things  
  + - last thing
  + 
  + Last words here.
  ```

- **heading and last, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way:
  nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **heading's first word**: a heading's first word changed; then `md2gdoc sync`, which should refuse. Exit 3; the way:
  exit 3 (sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's other content. The
  block it is in, the heading from 'Scope of all the work', could not be rewritten either: the write would lose
  formatting set in the gdoc, which no request is proven to put back there ('Scope'); the closing check: not run: no
  requests sent; the gdoc reads as the file after: no.

  What md2gdoc printed:

  ```text
  sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's other content. The block it 
      is in, the heading from 'Scope of all the work', could not be rewritten either: the write would lose formatting 
      set in the gdoc, which no request is proven to put back there ('Scope': a font). Nothing was written and 
      case.md.gdoc.json is as it was; `md2gdoc sync --replace case.md` writes the whole md to the gdoc instead, its 
      comments carried. Not in place: formatting set in the gdoc that the write would lose ('Scope': a font)
  ```

  The edit made in the file:

  ```text
  - ## Scope of all the work
  + ## Range of all the work
  ```

- **heading's first word, again**: `md2gdoc sync` again at once, the md put back: it must say in sync and send nothing.
  Exit 0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes;
  quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  - ## Range of all the work
  + ## Scope of all the work
  ```

- **line after a break**: a word changed in the second line of a paragraph of two; then `md2gdoc sync`, which should
  refuse. Exit 3; the way: exit 3 (sync refused: md2gdoc cannot yet write this change to the gdoc without risking the
  gdoc's other content. The block it is in, the paragraph from 'Iota kappa words second line of it.', could not be
  rewritten either: the write would lose formatting set in the gdoc, which no request is proven to put bac); the closing
  check: not run: no requests sent; the gdoc reads as the file after: no.

  What md2gdoc printed:

  ```text
  sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's other content. The block it 
      is in, the paragraph from 'Iota kappa words second line of it.', could not be rewritten either: the write would 
      lose formatting set in the gdoc, which no request is proven to put back there ('Iota': a font). Nothing was 
      written and case.md.gdoc.json is as it was; `md2gdoc sync --replace case.md` writes the whole md to the gdoc 
      instead, its comments carried. Not in place: hole W8: a hard break in a unit
  ```

  The edit made in the file:

  ```text
  - second line of it.
  + second line of this.
  ```

- **line after a break, again**: `md2gdoc sync` again at once, the md put back: it must say in sync and send nothing.
  Exit 0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes;
  quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  - second line of this.
  + second line of it.
  ```


**F2 a gdoc of a font, a size, a colour, a line spacing, centred** (input from live.py; the two runs agree byte for
byte):

- **formatting**: standing for a person's formatting in the editor, by gdocs API requests, one batch: all its text in
  Georgia, 18 PT and red, every paragraph centred at line spacing 150. Applied.

  The export:

  ```text
  - ## **Scope of the work**
  + ## Scope of the work
  ```

- **new texts**: a paragraph put in, an item put in and a word put in the heading; then `md2gdoc sync`. Exit 0; the way:
  requests; 3 requests in 1 batch; the closing check: passed; the gdoc reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 3 requests
  ```

  The edit made in the file:

  ```text
  - ## Scope of the work
  + ## Scope of all the work
  + New words stand here.
  + 
  + - new thing
  ```

  The export:

  ```text
  - ## Scope of the work
  + ## Scope of all the work
  + New words stand here.
  + 
  + - new thing  
  ```

- **new texts, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing
  written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **heading and last**: a heading put in, an item put last, a word put in a paragraph, and a paragraph put in at the
  gdoc's end; then `md2gdoc sync`. Exit 0; the way: requests; 5 requests in 1 batch; the closing check: passed; the gdoc
  reads as the file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 5 requests
  ```

  The edit made in the file:

  ```text
  - We ship on Friday morning.
  + We all ship on Friday morning.
  + 
  + ## Added heading
  + - last thing
  + Last words here.
  + 
  ```

  The export:

  ```text
  - We ship on Friday morning.
  + We all ship on Friday morning.
  + 
  + ## **Added heading**
  - - three things
  + - three things  
  + - last thing
  + 
  + Last words here.
  ```

- **heading and last, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way:
  nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```

- **heading's first word**: a heading's first word changed; then `md2gdoc sync`, which should refuse. Exit 3; the way:
  exit 3 (sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's other content. The
  block it is in, the heading from 'Scope of all the work', could not be rewritten either: its rewrite needs a request
  md2gdoc has not yet seen Google apply in that place. Nothing was written a); the closing check: not run: no requests
  sent; the gdoc reads as the file after: no.

  What md2gdoc printed:

  ```text
  sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's other content. The block it 
      is in, the heading from 'Scope of all the work', could not be rewritten either: its rewrite needs a request 
      md2gdoc has not yet seen Google apply in that place. Nothing was written and case.md.gdoc.json is as it was; 
      `md2gdoc sync --replace case.md` writes the whole md to the gdoc instead, its comments carried. Not in place: 
      formatting set in the gdoc that the write would lose ('Scope': a colour)
  ```

  The edit made in the file:

  ```text
  - ## Scope of all the work
  + ## Range of all the work
  ```

- **heading's first word, again**: `md2gdoc sync` again at once, the md put back: it must say in sync and send nothing.
  Exit 0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes;
  quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  - ## Range of all the work
  + ## Scope of all the work
  ```


**F2 words formatted in a heading, a table, code and items** (input from live.py; the two runs agree byte for byte):

- **formatting**: standing for a person's formatting in the editor, by gdocs API requests, one batch: `heading`,
  `second beta` and `Item one here` red; `cell one`, `alpha` in the code block, a paragraph's first word and another's
  last highlighted. Applied.
- **beside each**: one edit beside each: a word put in after the heading's red one, a word changed in the line above the
  red words, a word put in the cell, the code block's other line changed, a word changed in the item after the red one
  and an item put in last, a word put in before the paragraph's first word and one after the other's last; then
  `md2gdoc sync`. Exit 0; the way: requests; 11 requests in 1 batch; the closing check: passed; the gdoc reads as the
  file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 11 requests, a block rewrite of the paragraph from 'Beta first line second beta line.', a block rewrite of the list of 2 items from 'Item one here'
  ```

  The edit made in the file:

  ```text
  - ## Alpha heading words
  + ## Alpha heading new words
  - Beta first line  
  + Beta prime line  
  - | cell one | two |
  + | cell one more | two |
  - y = beta
  + y = gamma
  - - Item two here
  + - Item deux here
  + - Item last
  - Epsilon starts this one.
  + New Epsilon starts this one.
  - This one ends in zeta
  + This one ends in zeta end
  ```

  The export:

  ```text
  - ## **Alpha heading words**
  + ## **Alpha heading new words**
  - Beta first line  
  + Beta prime line  
  - | cell one | two |
  + | cell one more | two |
  - y = beta
  + y = gamma
  - - Item two here
  + - Item deux here  
  + - Item last
  - Epsilon starts this one.
  + New Epsilon starts this one.
  - This one ends in zeta
  + This one ends in zeta end
  ```

- **beside each, again**: `md2gdoc sync` again at once: it must say in sync and send nothing. Exit 0; the way: nothing
  written; the closing check: not run: no requests sent; the gdoc reads as the file after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


## F3: the green of a code span at a paragraph's end

Asked: The one request shape nine refused md edits wait for, `foregroundColor` on over a code span last in its
paragraph, sent by md2gdoc's own `sync` with the guard of the block rewrite off for the run alone.

Measured: 1 measurement, each on two gdocs; the two runs agree in all 1. The file is [item-F3.json](item-F3.json).

Gathered from the file:

- F3 gdoc 1, CS-003 and 3 more, run A: `CS-003 F03 CS-004 F03 CS-503 F01 CB-031 F15`: exit 0, 38 requests, closing check
  passed; against the model every field the same; the gdoc holds the md: yes; changed where the edit did not reach:
  words foregroundColor {"color": {"rgbColor": {"blue": 0.21960784, "green": 0.5019608, "red": 0.09411765}}} to null.
  `CS-003 F03 CS-004 F03 CS-503 F01 CB-031 F15, again`: quiet yes, the gdoc as last read yes.

**F3 gdoc 1, CS-003 and 3 more** (input from cases.py, CS-003, CS-004, CS-503, CB-031, joined by a blank line each; the
two runs agree byte for byte):

- **CS-003 F03 CS-004 F03 CS-503 F01 CB-031 F15**: the record's md edits made together: F03 of CS-003 (add a line after
  a code span line); F03 of CS-004 (add a line after a code span line); F01 of CS-503 (change a word); F15 of CB-031
  (join a prose line to the next line that holds text, whatever it is: a fence opener, a code line, a list item); then
  `md2gdoc sync`. Exit 0; the way: requests; 38 requests in 1 batch; the closing check: passed; the gdoc reads as the
  file after: yes.

  What md2gdoc printed:

  ```text
  synced https://docs.google.com/document/d/00000000000000000000000000000000000000000000/edit?usp=drivesdk by 38 requests, a block rewrite of the paragraph from 'A line with alpha and two and in it.', a block rewrite of the paragraph from 'alpha = 1', a block rewrite of the paragraph from 'alpha = 1 beta = 2 gamma = 3'
  ```

  The edit made in the file:

  ```text
  + ADDEDLINE `more`
  + `ADDEDLINE = 9`
  - `alpha = 1`  
  + `CHANGED = 1`  
  - Para before the block.
  - 
  - `span line one`
  + Para before the block.`span line one`
  ```

  The export:

  ```text
  - A line with `alpha` and  `two`  and   in it.
  + A line with `alpha` and  `two`  and   in it. ADDEDLINE `more`
  - `alpha = 1`
  + `alpha = 1` `ADDEDLINE = 9`
  - `alpha = 1`  
  + `CHANGED = 1`  
  - Para before the block.
  - 
  - `span line one`
  + Para before the block.`span line one`
  ```

- **CS-003 F03 CS-004 F03 CS-503 F01 CB-031 F15, again**: `md2gdoc sync` again at once: it must say in sync and send
  nothing. Exit 0; the way: nothing written; the closing check: not run: no requests sent; the gdoc reads as the file
  after: yes; quiet: yes.

  What md2gdoc printed:

  ```text
  in sync: neither case.md nor the Doc changed since the last sync
  ```

  The edit made in the file:

  ```text
  none
  ```


## Stage 4: the request shapes it sent

Each request shape a batch of stage 4 held that md2gdoc's `SHAPES` did not hold when it was sent, counted by
measurement. A measurement matches a shape where, in every step of it that sent the shape, the two runs agree byte for
byte and the model of a gdoc gives run A's gdoc and export after the step. A measurement marked *broken* had a batch
Google refused or one md2gdoc's closing check failed. A shape sent only by hand or in a forced rewrite (B2 to B5, B1's
hard break) is said so.

Each is grouped by the model of a gdoc as it is now, which PT-066's plan step 6 fixed to Google's answers in these same
measurements (a heading's bold, leading tabs, U+E907 dropped). Plan step 6 admitted to `SHAPES` only the 29 shapes plan
step 5's report (32fc1ed) found matched in every measurement, before the model was fitted to them
([tests/test_docmodel.py](../../test_docmodel.py) `STAGE_4_PROVEN`); the other 69 stay out (`STAGE_4_UNSETTLED`),
whatever group they stand in below, but those the rule of stage 5 admits since. Each shape says which.

**Matched in every measurement that sent it**: 67 shapes.

- `updateTextStyle bold off on a para paragraph, text, between edge and edge, over plain`: sent in 5 measurements,
  matched in 5; in `SHAPES`.
- `updateTextStyle italic off on a para paragraph, text, between edge and edge, over plain`: sent in 5 measurements,
  matched in 5; in `SHAPES`.
- `updateTextStyle link off on a para paragraph, text, between edge and edge, over plain`: sent in 5 measurements,
  matched in 5; in `SHAPES`.
- `updateTextStyle strikethrough off on a para paragraph, text, between edge and edge, over plain`: sent in 5
  measurements, matched in 5; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a para paragraph, text, between edge and edge, over plain`: sent in 5
  measurements, matched in 5; in `SHAPES`.
- `updateTextStyle link off on a heading paragraph, text, between edge and edge, over plain`: sent in 4 measurements,
  matched in 4; in `SHAPES`.
- `updateTextStyle strikethrough off on a heading paragraph, text, between edge and edge, over plain`: sent in 4
  measurements, matched in 4; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a heading paragraph, text, between edge and edge, over plain`: sent in 4
  measurements, matched in 4; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, paras, between empty and empty`:
  sent in 3 measurements, matched in 3; in `SHAPES`.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a heading 
paragraph, text, between edge and edge, over plain`:
  sent in 3 measurements, matched in 3; in `SHAPES`.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a para paragraph, 
text, between edge and edge, over plain`:
  sent in 3 measurements, matched in 3; in `SHAPES`.
- `updateTextStyle bold off on a bullet paragraph, text, between edge and edge, over plain`: sent in 3 measurements,
  matched in 3; in `SHAPES`.
- `updateTextStyle italic off on a bullet paragraph, text, between edge and edge, over plain`: sent in 3 measurements,
  matched in 3; in `SHAPES`.
- `updateTextStyle italic off on a heading paragraph, text, between edge and edge, over plain`: sent in 3 measurements,
  matched in 3; in `SHAPES`.
- `updateTextStyle link off on a bullet paragraph, text, between edge and edge, over plain`: sent in 3 measurements,
  matched in 3; in `SHAPES`.
- `updateTextStyle strikethrough off on a bullet paragraph, text, between edge and edge, over plain`: sent in 3
  measurements, matched in 3; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a bullet paragraph, text, between edge and edge, over plain`: sent in 3
  measurements, matched in 3; in `SHAPES`.
- `deleteContentRange on a para paragraph, text, between edge and edge, over styled`: sent in 2 measurements, matched in
  2; in `SHAPES`.
- `deleteParagraphBullets on a bullet paragraph, paras, between empty and empty`: sent in 2 measurements, matched in 2;
  in `SHAPES`.
- `deleteParagraphBullets on a para paragraph, text, between edge and edge`: sent in 2 measurements, matched in 2; in
  `SHAPES`.
- `deleteParagraphBullets on a para paragraph, text, between empty and empty`: sent in 2 measurements, matched in 2; in
  `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, text, between edge and edge`:
  sent in 2 measurements, matched in 2; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, text, between empty and empty`:
  sent in 2 measurements, matched in 2; in `SHAPES`.
- `updateParagraphStyle normal on a para paragraph, text, between edge and edge`: sent in 2 measurements, matched in 2;
  in `SHAPES`.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a bullet 
paragraph, paras, between edge and edge, over plain`:
  sent in 2 measurements, matched in 2; in `SHAPES`.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a bullet 
paragraph, text, between edge and edge, over plain`:
  sent in 2 measurements, matched in 2; in `SHAPES`.
- `updateTextStyle bold off on a bullet paragraph, paras, between edge and edge, over plain`: sent in 2 measurements,
  matched in 2; in `SHAPES`.
- `updateTextStyle italic off on a bullet paragraph, paras, between edge and edge, over plain`: sent in 2 measurements,
  matched in 2; in `SHAPES`.
- `updateTextStyle link off on a bullet paragraph, paras, between edge and edge, over plain`: sent in 2 measurements,
  matched in 2; in `SHAPES`.
- `updateTextStyle strikethrough off on a bullet paragraph, paras, between edge and edge, over plain`: sent in 2
  measurements, matched in 2; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a bullet paragraph, paras, between edge and edge, over plain`: sent in 2
  measurements, matched in 2; in `SHAPES`.
- `createParagraphBullets BULLET_ARROW_DIAMOND_DISC on a para paragraph, paras, between empty and empty`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `createParagraphBullets BULLET_ARROW_DIAMOND_DISC on a para paragraph, text, between edge and empty`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `createParagraphBullets NUMBERED_DECIMAL_ALPHA_ROMAN on a para paragraph, paras, between empty and empty`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `deleteContentRange on a para paragraph, text, between edge and edge, over link`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `deleteParagraphBullets on a code paragraph, text, between empty and code`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a empty paragraph, paras, between para and empty`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a heading paragraph, text, between empty and empty`: sent in 1 measurement, matched in 1;
  sent only in batches md2gdoc does not plan for the edit (by hand or forced): B3 a paragraph opening with bold words
  made a heading by the block rewrite; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was
  changed for the answers.
- `deleteParagraphBullets on a heading paragraph, text, between heading and para`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `deleteParagraphBullets on a heading paragraph, text, between para and para`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a ordered paragraph, paras, between empty and empty`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `deleteParagraphBullets on a para paragraph, text, between edge and empty`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a para paragraph, text, between empty and edge`: sent in 1 measurement, matched in 1; sent
  only in batches md2gdoc does not plan for the edit (by hand or forced): B4 the last paragraph made a `*` item by the
  block rewrite, PA-001; in `SHAPES`.
- `insertText \n\nw astral,punctuation on a para paragraph, end, between plain and edge`: sent in 1 measurement, matched
  in 1; in `SHAPES` naming fewer classes, its characters now in `INSERT_PUNCTUATION`.
- `insertText \n\nw+ tab on a para paragraph, end, between plain and edge`: sent in 1 measurement, matched in 1; sent
  only in batches md2gdoc does not plan for the edit (by hand or forced): B5 four new items at depths 0, 1, 2 and 1 by
  leading tabs, PA-001; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the
  answers.
- `insertText w\nw on a ordered paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w\nw+ on a bullet paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w line break on a para paragraph, end, between plain and edge`: sent in 1 measurement, matched in 1; sent
  only in batches md2gdoc does not plan for the edit (by hand or forced): B1 PA-001, a hard break in a paragraph; in
  `SHAPES`.
- `insertText w symbol on a para paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES` naming fewer classes, its characters now in `INSERT_PUNCTUATION`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a code 
paragraph, text, between empty and code`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a empty 
paragraph, paras, between para and empty`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a heading 
paragraph, text, between empty and empty`:
  sent in 1 measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): B3 a
  paragraph opening with bold words made a heading by the block rewrite; not in `SHAPES`: the model gave the gdoc of no
  step that sent it before it was changed for the answers.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a heading 
paragraph, text, between heading and para`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a heading 
paragraph, text, between para and para`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, text, between edge and empty`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, text, between empty and edge`:
  sent in 1 measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): B4
  the last paragraph made a `*` item by the block rewrite, PA-001; in `SHAPES`.
- `updateParagraphStyle heading on a heading paragraph, text, between heading and para`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle heading on a heading paragraph, text, between para and para`: sent in 1 measurement, matched in
  1; in `SHAPES`.
- `updateParagraphStyle normal on a bullet paragraph, text, between bullet and bullet`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle normal on a bullet paragraph, text, between empty and bullet`: sent in 1 measurement, matched in
  1; in `SHAPES`.
- `updateParagraphStyle normal on a ordered paragraph, text, between empty and ordered`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle normal on a ordered paragraph, text, between ordered and empty`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle normal on a para paragraph, text, between empty and edge`: sent in 1 measurement, matched in 1;
  sent only in batches md2gdoc does not plan for the edit (by hand or forced): B4 the last paragraph made a `*` item by
  the block rewrite, PA-001; in `SHAPES`.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a para paragraph, 
paras, between edge and edge, over styled`:
  sent in 1 measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): B2
  the resets and the off styles on a heading, a list and styled words; in `SHAPES`.
- `updateTextStyle bold off on a heading paragraph, text, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): B3 a heading's bold
  cleared, HD-001; in `SHAPES`.
- `updateTextStyle italic off on a heading paragraph, text, between edge and edge, over styled`: sent in 1 measurement,
  matched in 1; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle link on on a para paragraph, part, between plain and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.

**Matched in some measurements, not in others**: 5 shapes.

- `updateParagraphStyle normal on a empty paragraph, text, between para and para`: sent in 3 measurements, matched in 1;
  not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten, U+E907 put in
  (broken); B1 CB-001 F21, a new code block at the end, U+E907 put in (broken); not in `SHAPES`: Google refused a batch
  that sent it.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, paras, between edge and edge`:
  sent in 2 measurements, matched in 1; not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the
  code block rewritten, U+E907 put in (broken); not in `SHAPES`: Google refused a batch that sent it.
- `updateParagraphStyle normal on a code paragraph, text, between empty and code`: sent in 2 measurements, matched in 1;
  not matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in `SHAPES`: the model gives a
  step that sent it, or an earlier recorded one, otherwise than Google.
- `updateParagraphStyle normal on a para paragraph, text, between edge and empty`: sent in 2 measurements, matched in 1;
  not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten, U+E907 put in
  (broken); not in `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a empty paragraph,
 paras, between edge and edge, over plain`:
  sent in 2 measurements, matched in 1; not matched in: B1 CB-001 F21, a new code block at the end, U+E907 put in
  (broken); not in `SHAPES`: Google refused a batch that sent it.

**Matched in none**: 26 shapes.

- `updateParagraphStyle normal on a para paragraph, text, between empty and para`: sent in 2 measurements, matched in 0;
  not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten, U+E907 put in
  (broken); B1 CB-001 F21, a new code block at the end, U+E907 put in (broken); not in `SHAPES`: Google refused a batch
  that sent it.
- `updateParagraphStyle normal on a para paragraph, text, between para and edge`: sent in 2 measurements, matched in 0;
  not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten, U+E907 put in
  (broken); B1 CB-001 F21, a new code block at the end, U+E907 put in (broken); not in `SHAPES`: Google refused a batch
  that sent it.
- `updateTextStyle bold off on a para paragraph, paras, between edge and edge, over plain`: sent in 2 measurements,
  matched in 0; not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten,
  U+E907 put in (broken); B1 CB-001 F21, a new code block at the end, U+E907 put in (broken); not in `SHAPES`: Google
  refused a batch that sent it.
- `updateTextStyle italic off on a para paragraph, paras, between edge and edge, over plain`: sent in 2 measurements,
  matched in 0; not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten,
  U+E907 put in (broken); B1 CB-001 F21, a new code block at the end, U+E907 put in (broken); not in `SHAPES`: Google
  refused a batch that sent it.
- `updateTextStyle link off on a para paragraph, paras, between edge and edge, over plain`: sent in 2 measurements,
  matched in 0; not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten,
  U+E907 put in (broken); B1 CB-001 F21, a new code block at the end, U+E907 put in (broken); not in `SHAPES`: Google
  refused a batch that sent it.
- `updateTextStyle strikethrough off on a para paragraph, paras, between edge and edge, over plain`: sent in 2
  measurements, matched in 0; not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block
  rewritten, U+E907 put in (broken); B1 CB-001 F21, a new code block at the end, U+E907 put in (broken); not in
  `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle weightedFontFamily off on a para paragraph, paras, between edge and edge, over plain`: sent in 2
  measurements, matched in 0; not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block
  rewritten, U+E907 put in (broken); B1 CB-001 F21, a new code block at the end, U+E907 put in (broken); not in
  `SHAPES`: Google refused a batch that sent it.
- `deleteParagraphBullets on a code paragraph, paras, between empty and para`: sent in 1 measurement, matched in 0; not
  matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in `SHAPES`: the model gave the
  gdoc of no step that sent it before it was changed for the answers.
- `deleteParagraphBullets on a empty paragraph, paras, between para and edge`: sent in 1 measurement, matched in 0; not
  matched in: B1 CB-001 F21, a new code block at the end, U+E907 put in (broken); not in `SHAPES`: Google refused a
  batch that sent it.
- `deleteParagraphBullets on a para paragraph, paras, between edge and edge`: sent in 1 measurement, matched in 0; not
  matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten, U+E907 put in (broken);
  not in `SHAPES`: Google refused a batch that sent it.
- `insertText \n\nw+ control on a para paragraph, end, between plain and edge`: sent in 1 measurement, matched in 0; not
  matched in: B1 CB-001 F21, a new code block at the end, U+E907 put in (broken); not in `SHAPES`: Google refused a
  batch that sent it.
- `insertText w\n\nw+ control on a para paragraph, start, between edge and edge`: sent in 1 measurement, matched in 0;
  not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten, U+E907 put in
  (broken); not in `SHAPES`: Google refused a batch that sent it.
- `insertText w\nw+ control,punctuation on a code paragraph, start, between edge and edge`: sent in 1 measurement,
  matched in 0; not matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in `SHAPES`: the
  model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a code 
paragraph, paras, between empty and para`:
  sent in 1 measurement, matched in 0; not matched in: B1 CB-028 F03, a line added inside an indented code block
  (broken); not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a empty 
paragraph, paras, between para and edge`:
  sent in 1 measurement, matched in 0; not matched in: B1 CB-001 F21, a new code block at the end, U+E907 put in
  (broken); not in `SHAPES`: Google refused a batch that sent it.
- `updateParagraphStyle normal on a code paragraph, text, between code and para`: sent in 1 measurement, matched in 0;
  not matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in `SHAPES`: the model gave
  the gdoc of no step that sent it before it was changed for the answers.
- `updateParagraphStyle normal on a para paragraph, text, between para and para`: sent in 1 measurement, matched in 0;
  not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code block rewritten, U+E907 put in
  (broken); not in `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a code paragraph, 
paras, between edge and edge, over plain`:
  sent in 1 measurement, matched in 0; not matched in: B1 CB-028 F03, a line added inside an indented code block
  (broken); not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a para paragraph, 
paras, between edge and edge, over plain`:
  sent in 1 measurement, matched in 0; not matched in: B1 CB-001 F15, a paragraph joined to the fence after it, the code
  block rewritten, U+E907 put in (broken); not in `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle bold off on a code paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 0; not matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in `SHAPES`: the
  model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle italic off on a code paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 0; not matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in `SHAPES`: the
  model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle link off on a code paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 0; not matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in `SHAPES`: the
  model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle strikethrough off on a code paragraph, paras, between edge and edge, over plain`: sent in 1
  measurement, matched in 0; not matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in
  `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle weightedFontFamily off on a code paragraph, paras, between edge and edge, over plain`: sent in 1
  measurement, matched in 0; not matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in
  `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle weightedFontFamily on on a code paragraph, part, between plain and edge, over plain`: sent in 1
  measurement, matched in 0; not matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in
  `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle weightedFontFamily on on a code paragraph, text, between edge and edge, over plain`: sent in 1
  measurement, matched in 0; not matched in: B1 CB-028 F03, a line added inside an indented code block (broken); not in
  `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.

## Stage 5: the request shapes it sent

Each request shape a batch of stage 5 held that md2gdoc did not hold proven when it was sent, counted as stage 4's are,
by the model of a gdoc as it is now, fixed to these answers; by the model as it was when the run was made 138 matched in
every measurement, 13 in some and 34 in none.

A match admits no shape by itself. A shape of stage 4 or 5 is in `SHAPES` by the rule of
[tests/test_docmodel.py](../../test_docmodel.py) `stage_rule` alone: Google applied every batch that sent it, stage 4's
too; the model gave the gdoc of a step that sent it before it was changed for that stage's answers; it gives every one
now, gdoc and export; a step that sent it left what its file asks for; and one sent by hand alone has a recipe of
md2gdoc's, with its guard. Each shape says which clause keeps it out.

**Matched in every measurement that sent it**: 184 shapes.

- `updateTextStyle bold off on a para paragraph, text, between edge and edge, over plain`: sent in 9 measurements,
  matched in 9; in `SHAPES`.
- `updateTextStyle italic off on a para paragraph, text, between edge and edge, over plain`: sent in 8 measurements,
  matched in 8; in `SHAPES`.
- `updateTextStyle link off on a para paragraph, text, between edge and edge, over plain`: sent in 8 measurements,
  matched in 8; in `SHAPES`.
- `updateTextStyle strikethrough off on a para paragraph, text, between edge and edge, over plain`: sent in 8
  measurements, matched in 8; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a para paragraph, text, between edge and edge, over plain`: sent in 8
  measurements, matched in 8; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, paras, between empty and empty`:
  sent in 4 measurements, matched in 4; in `SHAPES`.
- `updateParagraphStyle normal on a para paragraph, text, between edge and empty`: sent in 4 measurements, matched in 4;
  not in `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a bullet 
paragraph, paras, between edge and edge, over plain`:
  sent in 4 measurements, matched in 4; in `SHAPES`.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a para paragraph, 
paras, between edge and edge, over plain`:
  sent in 4 measurements, matched in 4; not in `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle bold off on a bullet paragraph, paras, between edge and edge, over plain`: sent in 4 measurements,
  matched in 4; in `SHAPES`.
- `updateTextStyle italic off on a bullet paragraph, paras, between edge and edge, over plain`: sent in 4 measurements,
  matched in 4; in `SHAPES`.
- `updateTextStyle link off on a bullet paragraph, paras, between edge and edge, over plain`: sent in 4 measurements,
  matched in 4; in `SHAPES`.
- `updateTextStyle strikethrough off on a bullet paragraph, paras, between edge and edge, over plain`: sent in 4
  measurements, matched in 4; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a bullet paragraph, paras, between edge and edge, over plain`: sent in 4
  measurements, matched in 4; in `SHAPES`.
- `createParagraphBullets BULLET_DISC_CIRCLE_SQUARE on a para paragraph, paras, between empty and empty`: sent in 2
  measurements, matched in 2; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; E2
  two lists side by side; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the
  answers.
- `deleteContentRange on a para paragraph, text, between edge and edge, over styled`: sent in 2 measurements, matched in
  2; in `SHAPES`.
- `insertText w\nw+ tab on a bullet paragraph, start, between edge and edge`: sent in 2 measurements, matched in 2; sent
  only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; E2 two lists side by side; not in
  `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `insertText w line break on a para paragraph, start, between edge and edge`: sent in 2 measurements, matched in 2; in
  `SHAPES`.
- `insertText w symbol on a code paragraph, start, between edge and edge`: sent in 2 measurements, matched in 2; in
  `SHAPES` naming fewer classes, its characters now in `INSERT_PUNCTUATION`.
- `updateParagraphStyle normal on a bullet paragraph, paras, between empty and empty`: sent in 2 measurements, matched
  in 2; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; E2 two lists side by
  side; not in `SHAPES`: sent by hand alone, and no recipe of md2gdoc's sends it.
- `updateParagraphStyle normal on a empty paragraph, text, between para and para`: sent in 2 measurements, matched in 2;
  not in `SHAPES`: Google refused a batch that sent it.
- `updateParagraphStyle normal on a heading paragraph, text, between heading and heading`: sent in 2 measurements,
  matched in 2; in `SHAPES`.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a bullet 
paragraph, paras, between edge and plain, over plain`:
  sent in 2 measurements, matched in 2; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2
  lists; E2 two lists side by side; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was
  changed for the answers.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a heading 
paragraph, text, between edge and edge, over plain`:
  sent in 2 measurements, matched in 2; in `SHAPES`.
- `updateTextStyle bold off on a bullet paragraph, paras, between edge and plain, over plain`: sent in 2 measurements,
  matched in 2; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; E2 two lists side
  by side; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle italic off on a bullet paragraph, paras, between edge and plain, over plain`: sent in 2 measurements,
  matched in 2; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; E2 two lists side
  by side; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle italic off on a heading paragraph, text, between edge and edge, over plain`: sent in 2 measurements,
  matched in 2; in `SHAPES`.
- `updateTextStyle link off on a bullet paragraph, paras, between edge and plain, over plain`: sent in 2 measurements,
  matched in 2; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; E2 two lists side
  by side; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle link off on a heading paragraph, text, between edge and edge, over plain`: sent in 2 measurements,
  matched in 2; in `SHAPES`.
- `updateTextStyle strikethrough off on a bullet paragraph, paras, between edge and plain, over plain`: sent in 2
  measurements, matched in 2; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; E2
  two lists side by side; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the
  answers.
- `updateTextStyle strikethrough off on a heading paragraph, text, between edge and edge, over plain`: sent in 2
  measurements, matched in 2; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a bullet paragraph, paras, between edge and plain, over plain`: sent in 2
  measurements, matched in 2; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; E2
  two lists side by side; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the
  answers.
- `updateTextStyle weightedFontFamily off on a heading paragraph, text, between edge and edge, over plain`: sent in 2
  measurements, matched in 2; in `SHAPES`.
- `createParagraphBullets BULLET_ARROW_DIAMOND_DISC on a para paragraph, text, between code and empty`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `createParagraphBullets BULLET_ARROW_DIAMOND_DISC on a para paragraph, text, between empty and empty`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `createParagraphBullets BULLET_CHECKBOX on a para paragraph, paras, between empty and empty`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `createParagraphBullets BULLET_CHECKBOX on a para paragraph, text, between box and box`: sent in 1 measurement,
  matched in 1; not in `SHAPES`: the model gives a step that sent it, or an earlier recorded one, otherwise than Google.
- `createParagraphBullets BULLET_DISC_CIRCLE_SQUARE on a ordered paragraph, paras, between empty and empty`: sent in 1
  measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; not
  in `SHAPES`: every step that sent it left its file wrong.
- `createParagraphBullets BULLET_DISC_CIRCLE_SQUARE on a para paragraph, paras, between empty and bullet`: sent in 1
  measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 two lists
  side by side; not in `SHAPES`: every step that sent it left its file wrong.
- `createParagraphBullets BULLET_DISC_CIRCLE_SQUARE on a para paragraph, paras, between empty and para`: sent in 1
  measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 two lists
  side by side; not in `SHAPES`: every step that sent it left its file wrong.
- `createParagraphBullets BULLET_DISC_CIRCLE_SQUARE on a para paragraph, paras, between para and empty`: sent in 1
  measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 two lists
  side by side; not in `SHAPES`: every step that sent it left its file wrong.
- `createParagraphBullets BULLET_DISC_CIRCLE_SQUARE on a para paragraph, text, between empty and bullet`: sent in 1
  measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 two lists
  side by side; in `SHAPES`.
- `createParagraphBullets NUMBERED_DECIMAL_ALPHA_ROMAN on a bullet paragraph, paras, between bullet and bullet`: sent in
  1 measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 two lists
  side by side; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `createParagraphBullets NUMBERED_DECIMAL_ALPHA_ROMAN on a bullet paragraph, paras, between empty and empty`: sent in 1
  measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; not
  in `SHAPES`: every step that sent it left its file wrong.
- `createParagraphBullets NUMBERED_DECIMAL_ALPHA_ROMAN on a para paragraph, paras, between empty and empty`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `createParagraphBullets NUMBERED_DECIMAL_ALPHA_ROMAN on a para paragraph, text, between empty and bullet`: sent in 1
  measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 two lists
  side by side; in `SHAPES`.
- `deleteContentRange on a outside paragraph, , between and `: sent in 1 measurement, matched in 1; sent only in batches
  md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a hard break; in `SHAPES` as
  `deleteContentRange whole table outside`, as `request_shapes` names it since.
- `deleteContentRange on a para paragraph, paras, between edge and styled, over plain`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `deleteContentRange on a quote paragraph, text, between edge and edge, over plain`: sent in 1 measurement, matched in
  1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a hard break;
  not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `deleteParagraphBullets on a box paragraph, paras, between empty and empty`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a box paragraph, text, between box and box`: sent in 1 measurement, matched in 1; not in
  `SHAPES`: the model gives a step that sent it, or an earlier recorded one, otherwise than Google.
- `deleteParagraphBullets on a bullet paragraph, text, between code and empty`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a bullet paragraph, text, between empty and bullet`: sent in 1 measurement, matched in 1;
  sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 two lists side by side; in `SHAPES`.
- `deleteParagraphBullets on a code paragraph, text, between code and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a empty paragraph, text, between edge and cell`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a empty paragraph, text, between edge and code`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a empty paragraph, text, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a empty paragraph, text, between para and code`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a empty paragraph, text, between para and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a heading paragraph, paras, between para and para`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a heading paragraph, text, between heading and heading`: sent in 1 measurement, matched in
  1; in `SHAPES`.
- `deleteParagraphBullets on a heading paragraph, text, between heading and para`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `deleteParagraphBullets on a heading paragraph, text, between para and para`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a ordered paragraph, paras, between empty and empty`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `deleteParagraphBullets on a para paragraph, paras, between edge and empty`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a para paragraph, paras, between edge and para`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a para paragraph, paras, between heading and ordered`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `deleteParagraphBullets on a para paragraph, paras, between heading and para`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a para paragraph, paras, between para and para`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a para paragraph, text, between code and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a para paragraph, text, between heading and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `deleteParagraphBullets on a quote paragraph, text, between empty and empty`: sent in 1 measurement, matched in 1;
  sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a hard break; not
  in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `insertTable on a empty paragraph, text, between para and para`: sent in 1 measurement, matched in 1; sent only in
  batches md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a hard break; in `SHAPES`.
- `insertText \n on a code paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in `SHAPES`.
- `insertText \nw\n on a heading paragraph, end, between plain and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText \nw\n on a heading paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText \nw spaces on a code paragraph, end, between styled and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w on a empty paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; sent only in
  batches md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a hard break; in `SHAPES` as
  `insertText w cell start edge edge`, as `request_shapes` names it since.
- `insertText w on a quote paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; sent only in
  batches md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a hard break; not in `SHAPES`:
  the model gave the gdoc of no step that sent it before it was changed for the answers.
- `insertText w\n on a para paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in `SHAPES`.
- `insertText w\n\nw on a para paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w\n\nw+ on a bullet paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; sent
  only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; not in `SHAPES`: the model gave the
  gdoc of no step that sent it before it was changed for the answers.
- `insertText w\n spaces on a para paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w\nw on a box paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in `SHAPES`.
- `insertText w\nw on a bullet paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w\nw on a ordered paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w\nw\n on a heading paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w format on a code paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w letter on a code paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w nbsp on a code paragraph, end, between styled and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w nbsp on a code paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w punctuation on a code paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES` naming fewer classes, its characters now in `INSERT_PUNCTUATION`.
- `insertText w punctuation on a para paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES` naming fewer classes, its characters now in `INSERT_PUNCTUATION`.
- `insertText w punctuation,symbol on a code paragraph, start, between edge and edge`: sent in 1 measurement, matched in
  1; in `SHAPES` naming fewer classes, its characters now in `INSERT_PUNCTUATION`.
- `insertText w punctuation,symbol on a para paragraph, start, between edge and edge`: sent in 1 measurement, matched in
  1; in `SHAPES` naming fewer classes, its characters now in `INSERT_PUNCTUATION`.
- `insertText w space on a code paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w spaces on a code paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w spaces on a code paragraph, start, between mark and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w symbol on a code paragraph, inside, between styled and styled`: sent in 1 measurement, matched in 1; in
  `SHAPES` naming fewer classes, its characters now in `INSERT_PUNCTUATION`.
- `insertText w tab on a code paragraph, start, between edge and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `insertText w tab on a code paragraph, start, between mark and edge`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `pinTableHeaderRows on a outside paragraph, , between and `: sent in 1 measurement, matched in 1; sent only in batches
  md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a hard break; not in `SHAPES`: the model
  gave the gdoc of no step that sent it before it was changed for the answers.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a code 
paragraph, text, between code and edge`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a empty 
paragraph, text, between edge and cell`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a empty 
paragraph, text, between edge and code`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a empty 
paragraph, text, between edge and edge`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a empty 
paragraph, text, between para and code`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a empty 
paragraph, text, between para and edge`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a heading 
paragraph, paras, between para and para`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a heading 
paragraph, text, between heading and heading`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a heading 
paragraph, text, between heading and para`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a heading 
paragraph, text, between para and para`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, paras, between edge and empty`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, paras, between edge and para`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, paras, between heading and ordered`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, paras, between heading and para`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, paras, between para and para`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, text, between code and edge`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, text, between code and empty`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, text, between empty and bullet`:
  sent in 1 measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2
  two lists side by side; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a para 
paragraph, text, between heading and edge`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateParagraphStyle fields 
alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,spaceAbove,spaceBelow,spacingMode on a quote 
paragraph, text, between empty and empty`:
  sent in 1 measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2
  tables, quotes and a hard break; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was
  changed for the answers.
- `updateParagraphStyle fields indentEnd,indentFirstLine,indentStart on a para paragraph, text, between empty and 
empty`:
  sent in 1 measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2
  tables, quotes and a hard break; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was
  changed for the answers.
- `updateParagraphStyle fields indentEnd,indentFirstLine,indentStart on a quote paragraph, text, between empty and 
empty`:
  sent in 1 measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2
  tables, quotes and a hard break; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was
  changed for the answers.
- `updateParagraphStyle fields indentFirstLine,indentStart,spaceAbove,spaceBelow on a para paragraph, text, between 
bullet and bullet`:
  sent in 1 measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2
  lists; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateParagraphStyle fields spacingMode on a bullet paragraph, text, between empty and para`: sent in 1 measurement,
  matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; not in `SHAPES`:
  the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateParagraphStyle fields spacingMode on a bullet paragraph, text, between para and empty`: sent in 1 measurement,
  matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; not in `SHAPES`:
  the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateParagraphStyle fields spacingMode on a bullet paragraph, text, between para and para`: sent in 1 measurement,
  matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 lists; not in `SHAPES`:
  the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateParagraphStyle heading on a heading paragraph, text, between heading and heading`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateParagraphStyle heading on a heading paragraph, text, between heading and para`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle heading on a heading paragraph, text, between para and heading`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle heading on a heading paragraph, text, between para and para`: sent in 1 measurement, matched in
  1; in `SHAPES`.
- `updateParagraphStyle normal on a box paragraph, text, between empty and box`: sent in 1 measurement, matched in 1; in
  `SHAPES`.
- `updateParagraphStyle normal on a bullet paragraph, text, between code and empty`: sent in 1 measurement, matched in
  1; in `SHAPES`.
- `updateParagraphStyle normal on a code paragraph, text, between code and edge`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `updateParagraphStyle normal on a empty paragraph, text, between edge and cell`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `updateParagraphStyle normal on a empty paragraph, text, between edge and code`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `updateParagraphStyle normal on a empty paragraph, text, between edge and edge`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `updateParagraphStyle normal on a empty paragraph, text, between para and code`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `updateParagraphStyle normal on a empty paragraph, text, between para and edge`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `updateParagraphStyle normal on a heading paragraph, text, between heading and edge`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle normal on a heading paragraph, text, between para and heading`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle normal on a heading paragraph, text, between para and ordered`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle normal on a ordered paragraph, text, between empty and ordered`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle normal on a ordered paragraph, text, between ordered and empty`: sent in 1 measurement, matched
  in 1; in `SHAPES`.
- `updateParagraphStyle normal on a para paragraph, text, between code and edge`: sent in 1 measurement, matched in 1;
  in `SHAPES`.
- `updateParagraphStyle normal on a para paragraph, text, between heading and empty`: sent in 1 measurement, matched in
  1; in `SHAPES`.
- `updateParagraphStyle normal on a quote paragraph, text, between empty and empty`: sent in 1 measurement, matched in
  1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a hard break;
  not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a box paragraph, 
paras, between edge and edge, over plain`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a code paragraph, 
text, between edge and edge, over plain`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a heading 
paragraph, paras, between edge and edge, over plain`:
  sent in 1 measurement, matched in 1; in `SHAPES`.
- `updateTextStyle backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off on a quote paragraph,
 text, between edge and edge, over plain`:
  sent in 1 measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2
  tables, quotes and a hard break; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was
  changed for the answers.
- `updateTextStyle bold off on a box paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle bold off on a bullet paragraph, text, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle bold off on a code paragraph, text, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle bold off on a para paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; not in `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle bold off on a quote paragraph, text, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a
  hard break; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle italic off on a box paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle italic off on a bullet paragraph, text, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle italic off on a code paragraph, text, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle italic off on a heading paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle italic off on a para paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; not in `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle italic off on a quote paragraph, text, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a
  hard break; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle link off on a box paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle link off on a bullet paragraph, text, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle link off on a code paragraph, text, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle link off on a heading paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; in `SHAPES`.
- `updateTextStyle link off on a para paragraph, paras, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; not in `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle link off on a quote paragraph, text, between edge and edge, over plain`: sent in 1 measurement,
  matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 tables, quotes and a
  hard break; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for the answers.
- `updateTextStyle strikethrough off on a box paragraph, paras, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle strikethrough off on a bullet paragraph, text, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle strikethrough off on a code paragraph, text, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle strikethrough off on a heading paragraph, paras, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle strikethrough off on a para paragraph, paras, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; not in `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle strikethrough off on a quote paragraph, text, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 tables,
  quotes and a hard break; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for
  the answers.
- `updateTextStyle strikethrough on on a para paragraph, part, between plain and edge, over plain`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle strikethrough on on a para paragraph, part, between plain and plain, over styled`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle strikethrough on on a para paragraph, part, between styled and styled, over styled`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a box paragraph, paras, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a bullet paragraph, text, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a code paragraph, text, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a heading paragraph, paras, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; in `SHAPES`.
- `updateTextStyle weightedFontFamily off on a para paragraph, paras, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; not in `SHAPES`: Google refused a batch that sent it.
- `updateTextStyle weightedFontFamily off on a quote paragraph, text, between edge and edge, over plain`: sent in 1
  measurement, matched in 1; sent only in batches md2gdoc does not plan for the edit (by hand or forced): E2 tables,
  quotes and a hard break; not in `SHAPES`: the model gave the gdoc of no step that sent it before it was changed for
  the answers.

**Matched in some measurements, not in others**: 0 shapes.


**Matched in none**: 1 shapes.

- `deleteContentRange on a para paragraph, paras, between edge and mark, over plain`: sent in 1 measurement, matched in
  0; not matched in: E1 gdoc 1, CB-001, LK-559, CS-503, CB-013, FT-001, CB-012, HD-001, HD-002 (broken); not in
  `SHAPES`: Google refused a batch that sent it.
