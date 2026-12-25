# The write-side pilot recording

What Google Docs answered to the requests that the table "the pilot" of
[PD-005](../../../chadkit/decisions/PD-005-one-reader-paired-texts.md) lists, sent live by [pilot.py](../pilot.py)
for PT-066, step 3 of the plan in [chadkit/work/PT-066.md](../../../chadkit/work/PT-066.md). It holds what was
observed, never what should happen. A sentence that opens "the measurement shows" is a reading of the files in this
folder and decides nothing: the rules of PD-005 it touches are the maintainer's to write again.

## How it was made

- **A measurement** is one new Doc made by `files.create` from the exact markdown of a case of
  [cases.py](../cases.py), `documents.get` and the export before, then a chain of steps. A step is one write (a
  `batchUpdate`, or `files.update` for a whole replace) and the read after it. Two task lists are the pilot's own,
  because rows 1 and 2 ask for a list of one-word items and one of two-word items and [cases.py](../cases.py) holds
  neither: `- [ ] Alpha`, `- [x] Beta`, `- [ ] Gamma`, and the same with ` task` after each word, between the two
  paragraphs every case has.
- **Twice.** Each measurement is made on two Docs, runs A and B, and the two are compared byte for byte once the ids
  are masked. Both are stored with `agree` and, where they differ, `differences`.
- **The read after a write** is the export read every two seconds until two reads agree and differ from the export
  before the write, where the write is text that must change it; otherwise until three reads agree, which proves
  nothing about the write being in them. Then `documents.get`, then one more export, which must be the settled one.
  A step named `later` writes nothing, waits 15 seconds and reads again, as a second sync would.
- **Every `batchUpdate`** carries the `requiredRevisionId` of the `documents.get` before it, but the edits of row 8
  that stand for another writer.
- **The files.** One file a row, `row-NN.json`, in the packed form of [store.py](../store.py), a value held more
  than once kept once under `store`: the row as PD-005 words it, each measurement's input, and for each run the
  requests as sent, Google's reply or refusal as received (`error`: `status`, `message`, `text`), the export and
  the `documents.get` after each step. Masked as the round-trip record is: no document id, revision id, name or
  address; the `documents.get` without its title, document style and named styles.
  [\_status.json](_status.json) holds the count of Docs. The ids of the Docs were kept outside the repository, in
  md2gdoc's config directory, with the count that stops the run at 120.
- **The account** is a personal Google account, the only kind tried, on one day, 2026-12-07.
- **The checks.** [tests/test_pilot.py](../../test_pilot.py) holds, with no network: every file parses and is whole;
  `agree` and `differences` computed again; no id or address in the folder; the inputs are the bytes of
  [cases.py](../cases.py); and this file written again from the row files by the `readme` command of
  [pilot.py](../pilot.py), so every number and every quoted string below is computed, and a sentence the files do
  not bear fails the run. It also runs the recorder against a fake of Google, which shows that the code runs and
  trashes what it creates and shows nothing of Google.

## How to read a row

Under each row: what PD-005 asks, what the measurement shows, then every step of run A with Google's answer and the
lines the step changed, `-` before a line as it was and `+` before it as it is. "The export" is the
`text/markdown` export, its trailing spaces kept. "The Doc's paragraphs" is the `documents.get` as one line a
paragraph: the named style where it is not `NORMAL_TEXT`, `bullet(...)` with the glyph the list gives that level
and the bullet's own text style, then each run of text as a JSON string with the names of its styles in braces
before it. It is shown where the export is unchanged and in the rows whose answer lies in styles, bullets or
objects. Run B is shown only where it differs.

## What was measured

52 measurements over 14 rows, each on two Docs. The two runs agree byte for byte in 52 of the 52; 0 measurements did not
finish. 104 Docs were created, of the 120 allowed for this pilot, and every one was trashed as its run ended; at the end
Drive listed none under the pilot's name outside the trash. Rows 12 to 14 are the pilot's own, and each says why it was
added.

| Row | What | Measurements | Runs agree | Docs |
| --- | --- | --- | --- | --- |
| 1 | a literal tick | 4 | 4 | 8 |
| 2 | strikethrough on a box's item | 4 | 4 | 8 |
| 3 | a new block by insertText | 8 | 8 | 16 |
| 4 | a footnote by requests | 2 | 2 | 4 |
| 5 | an image by a request | 2 | 2 | 4 |
| 6 | ticks by the literal form and by a whole replace | 4 | 4 | 8 |
| 7 | a chain of edits on one unit | 10 | 10 | 20 |
| 8 | another edit before and after the pilot's own | 2 | 2 | 4 |
| 9 | the literal form of a code block, a rule and a quote | 2 | 2 | 4 |
| 10 | a unit moved | 4 | 4 | 8 |
| 11 | text that needs an escape | 2 | 2 | 4 |
| 12 | what a ticked item keeps and passes on | 4 | 4 | 8 |
| 13 | a tick by requests, from a ticked item | 2 | 2 | 4 |
| 14 | a new box by createParagraphBullets | 2 | 2 | 4 |

Not measured, and why:

- A tick, an untick or a keystroke made by a person in the editor: no hand step was asked for. So what a box made by
  `createParagraphBullets` exports as once a person ticks it is not known.
- Whether the carry of R5 reads the literal forms of rows 1, 6 and 9 back as the file's units: the pilot holds their
  exports, and only row 7 was run through the simulation.
- A second sync by md2gdoc itself: no writer exists yet. What stands for it is a read after a wait.
- Row 8 with a person as the other writer, and with `targetRevisionId` in place of `requiredRevisionId`.
- A newline put in after a code block's closing mark; a new item in a numbered list; a table (`insertTable`,
  `insertTableRow`), which PD-005's table of the pilot has no row for.
- A Workspace account, and another day: every measurement is of one personal account on 2026-12-07.

## The answers on ticks

Each line here is borne by the row named, where the exact strings and the steps are.

- **A literal tick** (`[x] ` as text in an open box's item) exports as an open box and escaped text:
  `- [ ] \[x\] Alpha task one`. It is stable at a second read and gone, byte for byte, when the text is taken out
  (row 1). `[-] ` exports the same way, `- [ ] \[-\] Gamma task three` (row 6).
- **Strikethrough** on an open box's item exports as `- [ ] ~~Alpha task one~~`, not as a tick; on a ticked item as
  `- [x] ~~Beta task two~~` (row 2).
- **No field of `documents.get` shows a box's state**, in its usual form or its tabs form: a ticked item and an open
  one differ in their text alone. Only the export tells them apart (row 12).
- **No request ticks a box.** The request reference has no checked state; text, a text style, a paragraph made out
  of a ticked one and a bullet made again were tried, and none gave `- [x]` (rows 1, 2, 12, 13).
- **A request can untick one.** `deleteParagraphBullets` then `createParagraphBullets` with `BULLET_CHECKBOX` over a
  ticked item leaves an open box at its place, in 3 of 3 cases; in two of them the Doc then holds
  the item in a list of its own, which the export does not show (row 12).
- **A request can make a new open box**: `createParagraphBullets` with `BULLET_CHECKBOX` over a paragraph exports as
  `- [ ] Para after the block.`; over one item of a bullet list it turned the whole list into boxes (row 14).
- **A real tick stays** when the item's text is changed or wholly rewritten in place, and when an item is put in
  before or after it; the new item is always open (row 12). **It is lost** when the item is deleted and written
  again elsewhere, which is how a moved line is written (rows 6 and 10).
- **`createParagraphBullets` over a ticked item** keeps the tick and makes the export strike it, `- [x] ~~Beta task
  two~~`, with no strikethrough anywhere in `documents.get` (row 12).
- **A whole replace** gives real ticks for the file's `[x]`, open boxes for `[ ]` and `[-]`, and takes a literal
  tick out of the Doc (row 6).

## Where the measurements meet PD-005

The sentences of [PD-005](../../../chadkit/decisions/PD-005-one-reader-paired-texts.md) as it stood at commit c54459d
that these rows bear on; the record has since been written again from them.

- R6, the table's row "A box ticked or unticked", and "it has no request for a box's state": the measurement shows
  no request for a tick, and a pair of requests that unticks (row 12). Row 6 of the pilot's table calls "an untick
  of a real tick" a thing "which has no literal form" and sends it by a whole replace; it can be written with no
  whole replace.
- "What a literal tick exports as is unknown; if it is `- [ ] \[x\] text`, made-up runs give a conflict": it is
  that form, in 4 lists of 4 (row 1).
- "If a struck item exports as a tick or can be read as one, strikethrough is a third way": it does not export as
  a tick; it exports as `- [ ] ~~text~~`, which a reader can tell from both. Against reading `~~` as the tick: the
  export also strikes a really ticked item, with nothing struck in the Doc, once `createParagraphBullets` has been
  sent over it (rows 2 and 12).
- "A ticked line moved in the file becomes one too, since the moved item is written again": borne out, and a moved
  ticked item loses its real tick with or without the literal text (rows 6 and 10).
- R6, "A new paragraph, heading or item: `insertText` and the paragraph's style; how many newlines is pilot row
  3": after a paragraph one newline gives a second line of the same block in the export, two give a block of its
  own; the new paragraph takes the kind of the one it is put into, and at the end of a code block's last line it
  is a code line that no paragraph style takes out of the block (row 3).
- R6, "An image with any other address; a new code block, rule or quote: the literal form": the literal form
  exports as escaped text joined to the paragraph before it by hard breaks (row 9).
- R6, "A footnote: `createFootnote`, then its text in a second batch": works as said; the footnote exports with
  two spaces after `[^1]:` where the file's own exports with one, and the first batch alone leaves `[^1]:` empty,
  as R5 already has it for a footnote made in the Doc (rows 4 and 10).
- R6, "An image with a public address: `insertInlineImage`": works; the image comes back with no alt text and a
  `data:` address (row 5).
- R2, "the settled read after it is stored only when it differs from the read before in the units the command wrote
  and in no other unit's reading": a written list item can change another item's bytes, two spaces at its end, with
  its reading unchanged (row 6); and the revision id in a `batchUpdate`'s reply against the next `documents.get`
  tells whether another write came between (row 8).
- R1, "A push by edits carries the `requiredRevisionId` of that `documents.get`": a stale one is refused with HTTP
  400 and nothing of the batch is applied (row 8).
- "The measured properties", "Wrong is 0", and "As two syncs ... 5,842 of 5,842 second syncs clean": on the real
  chains of row 7 the simulation's third sync was judged wrong in 3 chains of 10, each the split of a unit
  inside a word, which these cases' recorded edits do not make. This is computed by the simulation from the pilot's
  exports, not observed at Google; it is so by the design's carry as of commit c54459d; the carry as since fixed gives
  38 of 38 clean ([design/results.txt](../design/results.txt), part 6).
- "The pilot takes 84 Docs, a new Doc for each case of each row and each way sent": this pilot made every
  measurement twice and took 104, with row 7 as one Doc a chain.

## Row 1: a literal tick

PD-005 asks. Sent: `[x] ` as text at the start of an open box's item. On: TL-001, TL-003, a list of one-word items, one
of two-word items. Read: Export, `documents.get`. Decides: What a literal tick exports as, and so whether R5 can read it
back.

Measured: 4 measurements, each on two Docs; the two runs agree in all 4. The file is [row-01.json](row-01.json).

The measurement shows:

- In each of the 4 lists, in both runs, the request was applied and the export gives the item as an open box followed by
  the text with its two brackets escaped: `- [ ] \[x\] Alpha task one` (TL-001), `- [ ] \[x\] Beta task two` (TL-003),
  `- [ ] \[x\] Alpha` (one-word), `- [ ] \[x\] Alpha task` (two-word). The export never says `- [x]` for it, and the Doc
  holds the four characters as text of the item behind a box that is open.
- The read 15 seconds later is the same export byte for byte, with the revision id unchanged. With the four characters
  taken out again, the export and the masked `documents.get` are those of before the tick, byte for byte.
- For R5 and the task-list outcome: this is the form PD-005 names as the bad case under "The task list under the
  default" (`- [ ] \[x\] text`). The export of a literal tick is an open box and three more characters of text, escaped,
  and nothing in it tells a literal tick from a person who typed `[x] ` into the item.

### The steps of row 1

**TL-001 literal tick** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for byte):

- **tick**: `[x] ` put in as text at the start of the open box's item `Alpha task one`. Applied.

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [ ] \[x\] Alpha task one  
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.
- **untick**: the four characters `[x] ` taken out again. Applied.

  The export:

  ```text
  - - [ ] \[x\] Alpha task one  
  + - [ ] Alpha task one  
  ```


**TL-003 literal tick** (input from [cases.py](../cases.py), TL-003; the two runs agree byte for byte):

- **tick**: `[x] ` put in as text at the start of the open box's item `Beta task two`. Applied.

  The export:

  ```text
  - - [ ] Beta task two
  + - [ ] \[x\] Beta task two
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.
- **untick**: the four characters `[x] ` taken out again. Applied.

  The export:

  ```text
  - - [ ] \[x\] Beta task two
  + - [ ] Beta task two
  ```


**one-word literal tick** (input from [pilot.py](../pilot.py): no case of [cases.py](../cases.py) holds such a list; the
two runs agree byte for byte):

- **tick**: `[x] ` put in as text at the start of the open box's item `Alpha`. Applied.

  The export:

  ```text
  - - [ ] Alpha  
  + - [ ] \[x\] Alpha  
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.
- **untick**: the four characters `[x] ` taken out again. Applied.

  The export:

  ```text
  - - [ ] \[x\] Alpha  
  + - [ ] Alpha  
  ```


**two-word literal tick** (input from [pilot.py](../pilot.py): no case of [cases.py](../cases.py) holds such a list; the
two runs agree byte for byte):

- **tick**: `[x] ` put in as text at the start of the open box's item `Alpha task`. Applied.

  The export:

  ```text
  - - [ ] Alpha task  
  + - [ ] \[x\] Alpha task  
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.
- **untick**: the four characters `[x] ` taken out again. Applied.

  The export:

  ```text
  - - [ ] \[x\] Alpha task  
  + - [ ] Alpha task  
  ```


## Row 2: strikethrough on a box's item

PD-005 asks. Sent: Strikethrough over a box's item. On: The same four. Read: Export. Decides: Whether a struck item
exports as `- [x]` or can be read as one: a third value for `tick`.

Measured: 4 measurements, each on two Docs; the two runs agree in all 4. The file is [row-02.json](row-02.json).

The measurement shows:

- In each of the 4 lists, in both runs, a struck open item does not export as `- [x]`. It exports as an open box with
  `~~` around its text: `- [ ] ~~Alpha task one~~` (TL-001), `- [ ] ~~Beta task two~~` (TL-003), `- [ ] ~~Alpha~~`
  (one-word), `- [ ] ~~Alpha task~~` (two-word). A struck ticked item keeps its tick: `- [x] ~~Beta task two~~`
  (TL-001), `- [x] ~~Alpha task one~~` (TL-003), `- [x] ~~Beta~~` (one-word), `- [x] ~~Beta task~~` (two-word).
- Sent over the item's text with the newline left out, the strikethrough is in the Doc on the whole run of text, its
  newline included, and on the bullet's own text style (`{"strikethrough": true}`); sending it again with the newline
  changed nothing, in the export or in `documents.get`.
- For the third value of `tick`: a struck open item can be told from an open one and from a ticked one in the export,
  with the item's words unchanged. Row 12 shows what stands against reading it as a tick: a really ticked item can
  export as `- [x] ~~text~~` while `documents.get` holds no strikethrough on it.

### The steps of row 2

**TL-001 strikethrough** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for byte):

- **strike the text**: strikethrough over the text of the open box's item `Alpha task one`, its newline left out.
  Applied.

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [ ] ~~Alpha task one~~  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Alpha task one\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"strikethrough": true}) {strikethrough}"Alpha task one\n"
  ```

- **strike the newline too**: strikethrough over the same item with the newline that ends it, which is where the Doc
  keeps the style of the item's bullet. Applied.
  The export and the Doc's paragraphs are as before.
- **strike the ticked item**: strikethrough over the text of the ticked box's item `Beta task two`. Applied.

  The export:

  ```text
  - - [x] Beta task two  
  + - [x] ~~Beta task two~~  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"strikethrough": true}) {strikethrough}"Beta task two\n"
  ```


**TL-003 strikethrough** (input from [cases.py](../cases.py), TL-003; the two runs agree byte for byte):

- **strike the text**: strikethrough over the text of the open box's item `Beta task two`, its newline left out.
  Applied.

  The export:

  ```text
  - - [ ] Beta task two
  + - [ ] ~~Beta task two~~
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"strikethrough": true}) {strikethrough}"Beta task two\n"
  ```

- **strike the newline too**: strikethrough over the same item with the newline that ends it, which is where the Doc
  keeps the style of the item's bullet. Applied.
  The export and the Doc's paragraphs are as before.
- **strike the ticked item**: strikethrough over the text of the ticked box's item `Alpha task one`. Applied.

  The export:

  ```text
  - - [x] Alpha task one  
  + - [x] ~~Alpha task one~~  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Alpha task one\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"strikethrough": true}) {strikethrough}"Alpha task one\n"
  ```


**one-word strikethrough** (input from [pilot.py](../pilot.py): no case of [cases.py](../cases.py) holds such a list;
the two runs agree byte for byte):

- **strike the text**: strikethrough over the text of the open box's item `Alpha`, its newline left out. Applied.

  The export:

  ```text
  - - [ ] Alpha  
  + - [ ] ~~Alpha~~  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Alpha\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"strikethrough": true}) {strikethrough}"Alpha\n"
  ```

- **strike the newline too**: strikethrough over the same item with the newline that ends it, which is where the Doc
  keeps the style of the item's bullet. Applied.
  The export and the Doc's paragraphs are as before.
- **strike the ticked item**: strikethrough over the text of the ticked box's item `Beta`. Applied.

  The export:

  ```text
  - - [x] Beta  
  + - [x] ~~Beta~~  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"strikethrough": true}) {strikethrough}"Beta\n"
  ```


**two-word strikethrough** (input from [pilot.py](../pilot.py): no case of [cases.py](../cases.py) holds such a list;
the two runs agree byte for byte):

- **strike the text**: strikethrough over the text of the open box's item `Alpha task`, its newline left out. Applied.

  The export:

  ```text
  - - [ ] Alpha task  
  + - [ ] ~~Alpha task~~  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Alpha task\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"strikethrough": true}) {strikethrough}"Alpha task\n"
  ```

- **strike the newline too**: strikethrough over the same item with the newline that ends it, which is where the Doc
  keeps the style of the item's bullet. Applied.
  The export and the Doc's paragraphs are as before.
- **strike the ticked item**: strikethrough over the text of the ticked box's item `Beta task`. Applied.

  The export:

  ```text
  - - [x] Beta task  
  + - [x] ~~Beta task~~  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"strikethrough": true}) {strikethrough}"Beta task\n"
  ```


## Row 3: a new block by insertText

PD-005 asks. Sent: A new block by `insertText`, with one newline and with two. On: PA-001, LI-001, CB-001, HD-001. Read:
Export. Decides: Which gives a block of its own.

Measured: 8 measurements, each on two Docs; the two runs agree in all 8. The file is [row-03.json](row-03.json).

The measurement shows:

- A newline put in by `insertText` at the end of a paragraph makes a paragraph of the kind it is put into, in every
  case: after a paragraph a paragraph, in a list an item (`- QQNEW para.`), after a heading a heading
  (`## **QQNEW para.**`), and at the end of a code block's last line a code line inside the fence, since the block's
  closing mark U+E907 stands in a paragraph of its own after that line.
- **After a paragraph, one newline does not give a block of its own.** The export gives the new paragraph as a second
  line of the block before it, behind a hard break of two spaces: `Alpha line one beta line two  ` and under it
  `QQNEW para.`, with no empty line between. Two newlines give a block of its own, an empty paragraph standing between
  the two in the Doc, as Google's own import puts one between any two blocks. The hard break is how the export writes
  any two plain paragraphs that stand side by side: it also joined `QQNEW para.  ` to `Para after the block.` once the
  new heading was made plain (HD-001).
- Two newlines leave the empty paragraph behind as a thing of its kind: in a list an empty item (`-   `, and `- ` once
  the new item was made plain), after a heading an empty heading (`## `), in a code block an empty code line.
- Made plain by `updateParagraphStyle` with `NORMAL_TEXT`, and by `deleteParagraphBullets` in the list, the new item and
  the new heading become paragraphs. The line put into the code block does not leave it: the Doc then shows
  `QQNEW para.` without the code's font and the export is unchanged, the line still inside the fence. Not measured: a
  newline put in after a block's closing mark.

### The steps of row 3

**PA-001 one newline** (input from [cases.py](../cases.py), PA-001; the two runs agree byte for byte):

- **insert**: `QQNEW para.` put in by `insertText` after one newline, at the end of the paragraph that holds
  `beta line two`. Applied.

  The export:

  ```text
  - Alpha line one beta line two
  + Alpha line one beta line two  
  + QQNEW para.
  ```

  The Doc's paragraphs:

  ```text
  + "QQNEW para.\n"
  ```

- **make it a plain paragraph**: the new paragraph given the style NORMAL_TEXT, and its bullet taken off where it has
  one. Applied.
  The export and the Doc's paragraphs are as before.

**PA-001 two newlines** (input from [cases.py](../cases.py), PA-001; the two runs agree byte for byte):

- **insert**: `QQNEW para.` put in by `insertText` after two newlines, at the end of the paragraph that holds
  `beta line two`. Applied.

  The export:

  ```text
  + QQNEW para.
  + 
  ```

  The Doc's paragraphs:

  ```text
  + "QQNEW para.\n"
  + "\n"
  ```

- **make it a plain paragraph**: the new paragraph given the style NORMAL_TEXT, and its bullet taken off where it has
  one. Applied.
  The export and the Doc's paragraphs are as before.

**LI-001 one newline** (input from [cases.py](../cases.py), LI-001; the two runs agree byte for byte):

- **insert**: `QQNEW para.` put in by `insertText` after one newline, at the end of the paragraph that holds
  `Gamma item three`. Applied.

  The export:

  ```text
  - - Gamma item three
  + - Gamma item three  
  + - QQNEW para.
  ```

  The Doc's paragraphs:

  ```text
  + bullet(-) "QQNEW para.\n"
  ```

- **make it a plain paragraph**: the new paragraph given the style NORMAL_TEXT, and its bullet taken off where it has
  one. Applied.

  The export:

  ```text
  - - Gamma item three  
  - - QQNEW para.
  + - Gamma item three
  + 
  + QQNEW para.
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "QQNEW para.\n"
  + "QQNEW para.\n"
  ```


**LI-001 two newlines** (input from [cases.py](../cases.py), LI-001; the two runs agree byte for byte):

- **insert**: `QQNEW para.` put in by `insertText` after two newlines, at the end of the paragraph that holds
  `Gamma item three`. Applied.

  The export:

  ```text
  - - Gamma item three
  + - Gamma item three  
  + -   
  + - QQNEW para.
  ```

  The Doc's paragraphs:

  ```text
  + bullet(-) "\n"
  + bullet(-) "QQNEW para.\n"
  ```

- **make it a plain paragraph**: the new paragraph given the style NORMAL_TEXT, and its bullet taken off where it has
  one. Applied.

  The export:

  ```text
  - -   
  - - QQNEW para.
  + - 
  + 
  + QQNEW para.
  ```

  The Doc's paragraphs:

  ```text
  - bullet(-) "QQNEW para.\n"
  + "QQNEW para.\n"
  ```


**CB-001 one newline** (input from [cases.py](../cases.py), CB-001; the two runs agree byte for byte):

- **insert**: `QQNEW para.` put in by `insertText` after one newline, at the end of the paragraph that holds
  `gamma = 3`. Applied.

  The export:

  ```text
  + QQNEW para.
  ```

  The Doc's paragraphs:

  ```text
  + {fontSize,foregroundColor,Roboto Mono}"QQNEW para.\n"
  ```

- **make it a plain paragraph**: the new paragraph given the style NORMAL_TEXT, and its bullet taken off where it has
  one. Applied.
  The export is as before, byte for byte.

  The Doc's paragraphs:

  ```text
  - {fontSize,foregroundColor,Roboto Mono}"QQNEW para.\n"
  + "QQNEW para.\n"
  ```


**CB-001 two newlines** (input from [cases.py](../cases.py), CB-001; the two runs agree byte for byte):

- **insert**: `QQNEW para.` put in by `insertText` after two newlines, at the end of the paragraph that holds
  `gamma = 3`. Applied.

  The export:

  ```text
  + 
  + QQNEW para.
  ```

  The Doc's paragraphs:

  ```text
  + {fontSize,foregroundColor,Roboto Mono}"\n"
  + {fontSize,foregroundColor,Roboto Mono}"QQNEW para.\n"
  ```

- **make it a plain paragraph**: the new paragraph given the style NORMAL_TEXT, and its bullet taken off where it has
  one. Applied.
  The export is as before, byte for byte.

  The Doc's paragraphs:

  ```text
  - {fontSize,foregroundColor,Roboto Mono}"QQNEW para.\n"
  + "QQNEW para.\n"
  ```


**HD-001 one newline** (input from [cases.py](../cases.py), HD-001; the two runs agree byte for byte):

- **insert**: `QQNEW para.` put in by `insertText` after one newline, at the end of the paragraph that holds
  `Alpha heading here`. Applied.

  The export:

  ```text
  + ## **QQNEW para.**
  + 
  ```

  The Doc's paragraphs:

  ```text
  + HEADING_2 "QQNEW para.\n"
  ```

- **make it a plain paragraph**: the new paragraph given the style NORMAL_TEXT, and its bullet taken off where it has
  one. Applied.

  The export:

  ```text
  - ## **QQNEW para.**
  - 
  + QQNEW para.  
  ```

  The Doc's paragraphs:

  ```text
  - HEADING_2 "QQNEW para.\n"
  + "QQNEW para.\n"
  ```


**HD-001 two newlines** (input from [cases.py](../cases.py), HD-001; the two runs agree byte for byte):

- **insert**: `QQNEW para.` put in by `insertText` after two newlines, at the end of the paragraph that holds
  `Alpha heading here`. Applied.

  The export:

  ```text
  + ## 
  + 
  + ## **QQNEW para.**
  + 
  ```

  The Doc's paragraphs:

  ```text
  + HEADING_2 "\n"
  + HEADING_2 "QQNEW para.\n"
  ```

- **make it a plain paragraph**: the new paragraph given the style NORMAL_TEXT, and its bullet taken off where it has
  one. Applied.

  The export:

  ```text
  - ## **QQNEW para.**
  - 
  + QQNEW para.  
  ```

  The Doc's paragraphs:

  ```text
  - HEADING_2 "QQNEW para.\n"
  + "QQNEW para.\n"
  ```


## Row 4: a footnote by requests

PD-005 asks. Sent: `createFootnote`, then its text; and the first batch alone. On: PA-001, FN-001. Read: Export.
Decides: The footnote default, and what half of it leaves.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [row-04.json](row-04.json).

The measurement shows:

- `createFootnote` was applied in both cases and its reply holds the new footnote's id
  (`{"createFootnote": {"footnoteId": ...}}`), which the second batch needs: the text goes in by `insertText` with that
  id as `segmentId`.
- The first batch alone leaves a mark and an empty footnote: the export holds `[^1]` at the place and ends with the line
  `[^1]:` followed by two spaces (PA-001). With the text put in the line is `[^1]:  QQNOTE footnote text.`, two spaces
  after the colon, where a footnote that came in by `files.create` exports with one (`[^1]: The beta footnote text.`):
  the footnote Google makes opens with a space of its own.
- In a Doc that has a footnote, the new one is numbered by its place (`[^2]` in FN-001) and the first one's line is
  unchanged.

### The steps of row 4

**PA-001 footnote** (input from [cases.py](../cases.py), PA-001; the two runs agree byte for byte):

- **createFootnote**: `createFootnote` right after `beta line two`, and nothing else: the first batch alone. Applied,
  with the reply `{"createFootnote": {"footnoteId": "OBJECT_1"}}`.

  The export:

  ```text
  - Alpha line one beta line two
  + Alpha line one beta line two[^1]
  + 
  + [^1]:  
  ```

  The Doc's paragraphs:

  ```text
  - "Alpha line one beta line two\n"
  + "Alpha line one beta line two"<footnoteReference>"\n"
  ```

- **its text**: `QQNOTE footnote text.` put into the new footnote by `insertText`, in a second batch. Applied.

  The export:

  ```text
  - [^1]:  
  + [^1]:  QQNOTE footnote text.
  ```


**FN-001 footnote** (input from [cases.py](../cases.py), FN-001; the two runs agree byte for byte):

- **createFootnote**: `createFootnote` right after `Para after the block`, and nothing else: the first batch alone.
  Applied, with the reply `{"createFootnote": {"footnoteId": "OBJECT_2"}}`.

  The export:

  ```text
  - Para after the block.
  + Para after the block[^2].
  + 
  + [^2]:  
  ```

  The Doc's paragraphs:

  ```text
  - "Para after the block.\n"
  + "Para after the block"<footnoteReference>".\n"
  ```

- **its text**: `QQNOTE footnote text.` put into the new footnote by `insertText`, in a second batch. Applied.

  The export:

  ```text
  - [^2]:  
  + [^2]:  QQNOTE footnote text.
  ```


## Row 5: an image by a request

PD-005 asks. Sent: `insertInlineImage`. On: PA-001, IM-001. Read: Export. Decides: The image default.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [row-05.json](row-05.json).

The measurement shows:

- `insertInlineImage` with the public address `https://github.githubassets.com/favicons/favicon.png` was applied in both
  cases; the reply holds the new object's id.
- The export gives the image with no alt text, as a reference whose address is the image's bytes:
  `Para after the block.![][image1]` and at the end a line that opens `[image1]: <data:image/png;base64,`. In IM-001,
  whose own image came in by `files.create` and exports as `![alpha image][image1]`, the new one is `![][image2]`, and
  the two address lines hold the same bytes. So an image written by the request comes back as an image and its address
  does not: the file's address is a file-only part, as PD-005 has it for an imported image. The request has no field for
  the alt text.

### The steps of row 5

**PA-001 image** (input from [cases.py](../cases.py), PA-001; the two runs agree byte for byte):

- **insertInlineImage**: `insertInlineImage` of `https://github.githubassets.com/favicons/favicon.png` at the end of
  `Para after the block.`. Applied, with the reply `{"insertInlineImage": {"objectId": "OBJECT_1"}}`.

  The export:

  ```text
  - Para after the block.
  + Para after the block.![][image1]
  + 
  + [image1]: <data:image/png;base64,masked.868.bytes.71f38a2e3713ea2a>
  ```

  The Doc's paragraphs:

  ```text
  - "Para after the block.\n"
  + "Para after the block."<inlineObjectElement>"\n"
  ```


**IM-001 image** (input from [cases.py](../cases.py), IM-001; the two runs agree byte for byte):

- **insertInlineImage**: `insertInlineImage` of `https://github.githubassets.com/favicons/favicon.png` at the end of
  `Para after the block.`. Applied, with the reply `{"insertInlineImage": {"objectId": "OBJECT_2"}}`.

  The export:

  ```text
  - Para after the block.
  + Para after the block.![][image2]
  + 
  + [image2]: <data:image/png;base64,masked.868.bytes.71f38a2e3713ea2a>
  ```

  The Doc's paragraphs:

  ```text
  - "Para after the block.\n"
  + "Para after the block."<inlineObjectElement>"\n"
  ```


## Row 6: ticks by the literal form and by a whole replace

PD-005 asks. Sent: By the literal form: a tick (`[x] ` put in), an untick of a literal tick (it is taken out), `[ ]`
made `[-]` (`[-] ` put in), a ticked line moved (deleted and written again). By a whole replace: the same four, and an
untick of a real tick, which has no literal form. On: TL-001, TL-003. Read: Export, then a second sync's reads. Decides:
Whether the second sync is quiet and whether R2 can account for the read.

Measured: 4 measurements, each on two Docs; the two runs agree in all 4. The file is [row-06.json](row-06.json).

The measurement shows:

- **By the literal form.** `[-] ` put in as text exports like a literal tick, an open box and escaped text:
  `- [ ] \[-\] Gamma task three` (TL-001), `- [ ] \[-\] Beta task two` (TL-003). A ticked line moved, deleted and
  written again with `[x] ` as text, is at its new place an open box with the escaped text, `- [ ] \[x\] Beta task two`
  (TL-001), `- [ ] \[x\] Alpha task one` (TL-003): the real tick it had is gone from the Doc. The tick and the untick of
  a literal tick are row 1.
- The read after such a write differs from the read before in more than the written item where an item becomes or stops
  being the list's last: `- [ ] \[-\] Gamma task three` and `- [ ] \[-\] Beta task two` each gained two spaces at the
  end when another item was written after it, since in these exports every item but a list's last ends with two spaces.
  The item's reading is the same; its bytes are not.
- Each read 15 seconds after a literal write is the same export byte for byte with the same revision id: as far as the
  Doc goes, a second sync reads what the first left.
- **By a whole replace** (`files.update` with the changed file; TL-001 and TL-003). Every one was taken, and after each
  the export's items are the file's lines, with `[-]` and `[ ]` both as `[ ]`: a tick gives `- [x] Alpha task one`, the
  untick of a real tick `- [ ] Beta task two`, a moved ticked line keeps its tick at the new place, and `[ ]` made `[-]`
  leaves the export and the Doc's paragraphs as they were. A literal tick in the Doc is gone after a whole replace from
  the file in which that box is open: the export is the first import's byte for byte, and the masked `documents.get`
  differs from it only in the list having a new id. The read 15 seconds after the last replace is unchanged.
- For R2: after a whole replace the export's items were the file's in every step, and for the unchanged file the whole
  export was the first import's; after a literal write the read differs from the one before in the written item, and in
  the two spaces above.

### The steps of row 6

**TL-001 literal form** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for byte):

- **resolve**: `[-] ` put in as text at the start of the item `Gamma task three`, whose box the Doc shows open. Applied.

  The export:

  ```text
  - - [ ] Gamma task three
  + - [ ] \[-\] Gamma task three
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.
- **move a ticked line**: the ticked item `Beta task two` deleted and written again after the list's last item, with
  `[x] ` as text before it, in one batch. Applied.

  The export:

  ```text
  - - [x] Beta task two  
  - - [ ] \[-\] Gamma task three
  + - [ ] \[-\] Gamma task three  
  + - [ ] \[x\] Beta task two
  ```

- **later again**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.

**TL-001 whole replace** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for byte):

- **a literal tick first**: `[x] ` put in as text at the start of the open box's item `Alpha task one`, so that the Doc
  holds a literal tick. Applied.

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [ ] \[x\] Alpha task one  
  ```

- **untick the literal**: `files.update` with the case's markdown as it is, in which that box is open: the untick of a
  literal tick by a whole replace. Taken: `files.update` answered with no error.

  The export:

  ```text
  - - [ ] \[x\] Alpha task one  
  + - [ ] Alpha task one  
  ```

- **tick**: `files.update` with the file changed: `- [ ] Alpha task one` made `- [x] Alpha task one`. Taken:
  `files.update` answered with no error.

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [x] Alpha task one  
  ```

- **resolve**: `files.update` with the file changed: `- [ ] Gamma task three` made `- [-] Gamma task three`. Taken:
  `files.update` answered with no error.
  The export and the Doc's paragraphs are as before.
- **move**: `files.update` with the file changed: the ticked line `- [x] Beta task two` moved to the end of the list.
  Taken: `files.update` answered with no error.

  The export:

  ```text
  - - [x] Beta task two  
  - - [ ] Gamma task three
  + - [ ] Gamma task three  
  + - [x] Beta task two
  ```

- **untick**: `files.update` with the file changed: the really ticked `- [x] Beta task two` made `- [ ] Beta task two`.
  Taken: `files.update` answered with no error.

  The export:

  ```text
  - - [x] Beta task two
  + - [ ] Beta task two
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.

**TL-003 literal form** (input from [cases.py](../cases.py), TL-003; the two runs agree byte for byte):

- **resolve**: `[-] ` put in as text at the start of the item `Beta task two`, whose box the Doc shows open. Applied.

  The export:

  ```text
  - - [ ] Beta task two
  + - [ ] \[-\] Beta task two
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.
- **move a ticked line**: the ticked item `Alpha task one` deleted and written again after the list's last item, with
  `[x] ` as text before it, in one batch. Applied.

  The export:

  ```text
  - - [x] Alpha task one  
  - - [ ] \[-\] Beta task two
  + - [ ] \[-\] Beta task two  
  + - [ ] \[x\] Alpha task one
  ```

- **later again**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.

**TL-003 whole replace** (input from [cases.py](../cases.py), TL-003; the two runs agree byte for byte):

- **a literal tick first**: `[x] ` put in as text at the start of the open box's item `Beta task two`, so that the Doc
  holds a literal tick. Applied.

  The export:

  ```text
  - - [ ] Beta task two
  + - [ ] \[x\] Beta task two
  ```

- **untick the literal**: `files.update` with the case's markdown as it is, in which that box is open: the untick of a
  literal tick by a whole replace. Taken: `files.update` answered with no error.

  The export:

  ```text
  - - [ ] \[x\] Beta task two
  + - [ ] Beta task two
  ```

- **tick**: `files.update` with the file changed: `- [-] Beta task two` made `- [x] Beta task two`. Taken:
  `files.update` answered with no error.

  The export:

  ```text
  - - [ ] Beta task two
  + - [x] Beta task two
  ```

- **resolve**: `files.update` with the file changed: the ticked `- [X] Alpha task one` made `- [-] Alpha task one`.
  Taken: `files.update` answered with no error.

  The export:

  ```text
  - - [x] Alpha task one  
  + - [ ] Alpha task one  
  ```

- **move**: `files.update` with the file changed: the ticked line `- [x] Beta task two` moved to the start of the list.
  Taken: `files.update` answered with no error.

  The export:

  ```text
  - - [ ] Alpha task one  
  - - [x] Beta task two
  + - [x] Beta task two  
  + - [ ] Alpha task one
  ```

- **untick**: `files.update` with the file changed: the really ticked `- [x] Beta task two` made `- [ ] Beta task two`.
  Taken: `files.update` answered with no error.

  The export:

  ```text
  - - [x] Beta task two  
  + - [ ] Beta task two  
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.

## Row 7: a chain of edits on one unit

PD-005 asks. Sent: Edit A, a read, edit B on the same unit, a read. On: 10 cases, 3 pairs of ordinary edits. Read:
Exports. Decides: The carry on a real chain, run through the simulation.

Measured: 10 measurements, each on two Docs; the two runs agree in all 10. The file is [row-07.json](row-07.json).

The measurement shows:

- 10 chains, each one Doc with the record's own edits made one after the other on the case's unit and a settled read
  after each: D17 (`MIDDLE` put in right after the case's word), D03 (a line added after that line), D06 (the unit split
  right after the word) and D01 (the word changed). 38 edits were applied, which is 28 pairs of an edit and the next on
  the same unit, and the export moved after every one. Not sent, since the chain's own first edit had taken its needle
  out of the Doc: D03 of CB-001, D03 of CB-018; those chains hold three edits. This is where the pilot departs from the
  table's count of Docs: one Doc a chain, not one a pair.
- After D17 the word is `AlphaMIDDLE`, so D06 splits the unit in the middle of a word. In the round-trip record the same
  D06 of these cases is made on the import, where it falls at the word's end.
- **Computed, not observed**: the chains run through the design's simulation ([design/sim.py](../design/sim.py)) by the
  `carry` command of [pilot.py](../pilot.py), stored in [row-07-carry.json](row-07-carry.json). As one sync after each
  edit, the file and the last export being what the sync before left: 35 carries, 32 clean, 3 judged wrong, 0 stopped; a
  chain ends at its first carry that is not clean, which left 3 steps not run. As one sync that meets the first two,
  three or four edits together: 38 carries, 36 clean, 0 judged wrong, 2 a conflict (TB-001 D06, TB-001 D01).
- **The 3 wrong carries are all D06, the split inside a word, where the Doc's two halves are two units** (HD-001,
  LI-001, TL-001: a heading, a list item, a task item). The judge's cause is
  `words and blocks: the file's change is not the Doc's change`. In HD-001 the Doc split `AlphaMIDDLE` into `Alpha` and
  `MIDDLE`, and the carry wrote the file's line `## AlphaMIDDLE heading here` as `## AlphaMIDDLE` and `## heading here`:
  split at the word's end, not where the Doc was split, and the carry's own check passed it. Where the same split stays
  one unit in the export, a hard break in a paragraph or a space in a table cell, the carry is clean (PA-001, LK-001,
  EN-002, TB-001), as it is in a code block.
- [row-07-carry.json](row-07-carry.json) and its 3 wrong chains of 10 were computed with the design's carry as of commit
  c54459d; the carry as since fixed carries 38 of 38 clean, one sync after each edit
  ([design/results.txt](../design/results.txt), part 6).

### The steps of row 7

**CB-001 chain** (input from [cases.py](../cases.py), CB-001; the two runs agree byte for byte):

- **D17**: the record's edit D17 of CB-001: text in the middle of a code line. Applied.

  The export:

  ```text
  - alpha = 1
  + alphaMIDDLE = 1
  ```

- **D03**: the record's edit D03 of CB-001: add a line after a code line by a paragraph break. Not sent: the needle is
  not in the Doc's text.
- **D06**: the record's edit D06 of CB-001: split a code line by a paragraph break. Applied.

  The export:

  ```text
  - alphaMIDDLE = 1
  + alpha
  + MIDDLE = 1
  ```

- **D01**: the record's edit D01 of CB-001: change a word. Applied.

  The export:

  ```text
  - alpha
  + CHANGED
  ```


**CB-018 chain** (input from [cases.py](../cases.py), CB-018; the two runs agree byte for byte):

- **D17**: the record's edit D17 of CB-018: text in the middle of a code line. Applied.

  The export:

  ```text
  - alpha = 1
  + alphaMIDDLE = 1
  ```

- **D03**: the record's edit D03 of CB-018: add a line after a code line by a paragraph break. Not sent: the needle is
  not in the Doc's text.
- **D06**: the record's edit D06 of CB-018: split a code line by a paragraph break. Applied.

  The export:

  ```text
  - alphaMIDDLE = 1
  + alpha
  + MIDDLE = 1
  ```

- **D01**: the record's edit D01 of CB-018: change a word. Applied.

  The export:

  ```text
  - alpha
  + CHANGED
  ```


**CB-501 chain** (input from [cases.py](../cases.py), CB-501; the two runs agree byte for byte):

- **D17**: the record's edit D17 of CB-501: text in the middle of a code line. Applied.

  The export:

  ```text
  - alpha = 1
  + alphaMIDDLE = 1
  ```

- **D03**: the record's edit D03 of CB-501: add a line after a code line by a paragraph break. Applied.

  The export:

  ```text
  + ADDEDLINE
  ```

- **D06**: the record's edit D06 of CB-501: split a code line by a paragraph break. Applied.

  The export:

  ```text
  - alphaMIDDLE = 1
  + alpha
  + MIDDLE = 1
  ```

- **D01**: the record's edit D01 of CB-501: change a word. Applied.

  The export:

  ```text
  - alpha
  + CHANGED
  ```


**HD-001 chain** (input from [cases.py](../cases.py), HD-001; the two runs agree byte for byte):

- **D17**: the record's edit D17 of HD-001: text in the middle of a heading line. Applied.

  The export:

  ```text
  - ## **Alpha heading here**
  + ## **AlphaMIDDLE heading here**
  ```

- **D03**: the record's edit D03 of HD-001: add a line after a heading line by a paragraph break. Applied.

  The export:

  ```text
  + ## **ADDEDLINE**
  + 
  ```

- **D06**: the record's edit D06 of HD-001: split a heading line by a paragraph break. Applied.

  The export:

  ```text
  - ## **AlphaMIDDLE heading here**
  + ## **Alpha**
  + 
  + ## **MIDDLE heading here**
  ```

- **D01**: the record's edit D01 of HD-001: change a word. Applied.

  The export:

  ```text
  - ## **Alpha**
  + ## **CHANGED**
  ```


**LI-001 chain** (input from [cases.py](../cases.py), LI-001; the two runs agree byte for byte):

- **D17**: the record's edit D17 of LI-001: text in the middle of a list item line. Applied.

  The export:

  ```text
  - - Alpha item one  
  + - AlphaMIDDLE item one  
  ```

- **D03**: the record's edit D03 of LI-001: add a line after a list item line by a paragraph break. Applied.

  The export:

  ```text
  + - ADDEDLINE  
  ```

- **D06**: the record's edit D06 of LI-001: split a list item line by a paragraph break. Applied.

  The export:

  ```text
  - - AlphaMIDDLE item one  
  + - Alpha  
  + - MIDDLE item one  
  ```

- **D01**: the record's edit D01 of LI-001: change a word. Applied.

  The export:

  ```text
  - - Alpha  
  + - CHANGED  
  ```


**TB-001 chain** (input from [cases.py](../cases.py), TB-001; the two runs agree byte for byte):

- **D17**: the record's edit D17 of TB-001: text in the middle of a table cell line. Applied.

  The export:

  ```text
  - | alpha cell | one |
  + | alphaMIDDLE cell | one |
  ```

- **D03**: the record's edit D03 of TB-001: add a line after a table cell line by a paragraph break. Applied.

  The export:

  ```text
  - | alphaMIDDLE cell | one |
  + | alphaMIDDLE cell ADDEDLINE | one |
  ```

- **D06**: the record's edit D06 of TB-001: split a table cell line by a paragraph break. Applied.

  The export:

  ```text
  - | alphaMIDDLE cell ADDEDLINE | one |
  + | alpha MIDDLE cell ADDEDLINE | one |
  ```

- **D01**: the record's edit D01 of TB-001: change a word. Applied.

  The export:

  ```text
  - | alpha MIDDLE cell ADDEDLINE | one |
  + | CHANGED MIDDLE cell ADDEDLINE | one |
  ```


**TL-001 chain** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for byte):

- **D17**: the record's edit D17 of TL-001: text in the middle of a task item line. Applied.

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [ ] AlphaMIDDLE task one  
  ```

- **D03**: the record's edit D03 of TL-001: add a line after a task item line by a paragraph break. Applied.

  The export:

  ```text
  + - [ ] ADDEDLINE  
  ```

- **D06**: the record's edit D06 of TL-001: split a task item line by a paragraph break. Applied.

  The export:

  ```text
  - - [ ] AlphaMIDDLE task one  
  + - [ ] Alpha  
  + - [ ] MIDDLE task one  
  ```

- **D01**: the record's edit D01 of TL-001: change a word. Applied.

  The export:

  ```text
  - - [ ] Alpha  
  + - [ ] CHANGED  
  ```


**PA-001 chain** (input from [cases.py](../cases.py), PA-001; the two runs agree byte for byte):

- **D17**: the record's edit D17 of PA-001: text in the middle of a paragraph line. Applied.

  The export:

  ```text
  - Alpha line one beta line two
  + AlphaMIDDLE line one beta line two
  ```

- **D03**: the record's edit D03 of PA-001: add a line after a paragraph line by a paragraph break. Applied.

  The export:

  ```text
  - AlphaMIDDLE line one beta line two
  + AlphaMIDDLE line one beta line two  
  + ADDEDLINE
  ```

- **D06**: the record's edit D06 of PA-001: split a paragraph line by a paragraph break. Applied.

  The export:

  ```text
  - AlphaMIDDLE line one beta line two  
  + Alpha  
  + MIDDLE line one beta line two  
  ```

- **D01**: the record's edit D01 of PA-001: change a word. Applied.

  The export:

  ```text
  - Alpha  
  + CHANGED  
  ```


**LK-001 chain** (input from [cases.py](../cases.py), LK-001; the two runs agree byte for byte):

- **D17**: the record's edit D17 of LK-001: text in the middle of a link line. Applied.

  The export:

  ```text
  - A line with [alpha link](https://example.com/page-one) in it.
  + A line with [alphaMIDDLE link](https://example.com/page-one) in it.
  ```

- **D03**: the record's edit D03 of LK-001: add a line after a link line by a paragraph break. Applied.

  The export:

  ```text
  - A line with [alphaMIDDLE link](https://example.com/page-one) in it.
  + A line with [alphaMIDDLE link](https://example.com/page-one) in it.  
  + ADDEDLINE
  ```

- **D06**: the record's edit D06 of LK-001: split a link line by a paragraph break. Applied.

  The export:

  ```text
  - A line with [alphaMIDDLE link](https://example.com/page-one) in it.  
  + A line with [alpha](https://example.com/page-one)  
  + [MIDDLE link](https://example.com/page-one) in it.  
  ```

- **D01**: the record's edit D01 of LK-001: change a word. Applied.

  The export:

  ```text
  - A line with [alpha](https://example.com/page-one)  
  + A line with CHANGED  
  ```


**EN-002 chain** (input from [cases.py](../cases.py), EN-002; the two runs agree byte for byte):

- **D17**: the record's edit D17 of EN-002: text in the middle of a escape line. Applied.

  The export:

  ```text
  - A line with alpha \*star\* \_under\_ \# \[x\] \\ \` end.
  + A line with alphaMIDDLE \*star\* \_under\_ \# \[x\] \\ \` end.
  ```

- **D03**: the record's edit D03 of EN-002: add a line after a escape line by a paragraph break. Applied.

  The export:

  ```text
  - A line with alphaMIDDLE \*star\* \_under\_ \# \[x\] \\ \` end.
  + A line with alphaMIDDLE \*star\* \_under\_ \# \[x\] \\ \` end.  
  + ADDEDLINE
  ```

- **D06**: the record's edit D06 of EN-002: split a escape line by a paragraph break. Applied.

  The export:

  ```text
  - A line with alphaMIDDLE \*star\* \_under\_ \# \[x\] \\ \` end.  
  + A line with alpha  
  + MIDDLE \*star\* \_under\_ \# \[x\] \\ \` end.  
  ```

- **D01**: the record's edit D01 of EN-002: change a word. Applied.

  The export:

  ```text
  - A line with alpha  
  + A line with CHANGED  
  ```


## Row 8: another edit before and after the pilot's own

PD-005 asks. Sent: An edit put between `documents.get` and the `batchUpdate`; and one put between the `batchUpdate` and
the read after it. On: PA-001, TL-001. Read: The status and the error; the read. Decides: Whether a refused revision is
read again and planned again, or exit 3; and R2's "the state stays".

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [row-08.json](row-08.json).

The measurement shows:

- An edit put between the `documents.get` and the pilot's `batchUpdate`: the pilot's, sent with the `requiredRevisionId`
  of that `documents.get`, was refused with HTTP 400 and the message
  `The required revision ID 'REVISION_ID' does not match the latest revision.` (the id masked), in both cases and both
  runs. Nothing of it is in the Doc after it; the other edit is. Read again and planned again from the new
  `documents.get`, the same change was applied.
- An edit put right after the pilot's, before any read: both are in the read after, so that read differs from the read
  before in a unit the pilot did not write (`QQLATE Para before the block.`). The revision id of that read is not the
  one in the reply to the pilot's batch.
- In every other applied `batchUpdate` of the pilot, 234 steps over all rows and both runs, the `documents.get` read
  after it holds the revision id the reply gave (`writeControl.requiredRevisionId`); and in all 24 reads made after a
  wait with nothing written, the revision id is the one read before the wait. So the reply's revision id against the
  next `documents.get` says whether anyone wrote between the write and the read, which is what R2's "the state stays"
  needs to know. The other writer here was the same account through the API, not a person in the editor.

### The steps of row 8

**PA-001 another edit** (input from [cases.py](../cases.py), PA-001; the two runs agree byte for byte):

- **an edit before the pilot's**: after the `documents.get`, another batchUpdate puts `QQTHEIRS ` before
  `Para after the block.`; then the pilot's puts `QQOURS ` before `Alpha line one` with the `requiredRevisionId` of that
  `documents.get`. Refused: HTTP 400, `The required revision ID 'REVISION_ID' does not match the latest revision.` The
  other edit, sent first: applied.

  The export:

  ```text
  - Para after the block.
  + QQTHEIRS Para after the block.
  ```

- **read and planned again**: `QQOURS ` before `Alpha line one` planned again from a new `documents.get`, with its
  `requiredRevisionId`. Applied.

  The export:

  ```text
  - Alpha line one beta line two
  + QQOURS Alpha line one beta line two
  ```

- **an edit after the pilot's**: the pilot's batchUpdate puts `QQSECOND ` before `Alpha line one` with the
  `requiredRevisionId`; right after its answer and before any read, another batchUpdate puts `QQLATE ` at the start of
  the Doc. Applied. The other edit, sent after: applied.
  The revision id read after it is not the one in the reply.

  The export:

  ```text
  - Para before the block.
  + QQLATE Para before the block.
  - QQOURS Alpha line one beta line two
  + QQOURS QQSECOND Alpha line one beta line two
  ```


**TL-001 another edit** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for byte):

- **an edit before the pilot's**: after the `documents.get`, another batchUpdate puts `QQTHEIRS ` before
  `Para after the block.`; then the pilot's puts `QQOURS ` before `Alpha task one` with the `requiredRevisionId` of that
  `documents.get`. Refused: HTTP 400, `The required revision ID 'REVISION_ID' does not match the latest revision.` The
  other edit, sent first: applied.

  The export:

  ```text
  - Para after the block.
  + QQTHEIRS Para after the block.
  ```

- **read and planned again**: `QQOURS ` before `Alpha task one` planned again from a new `documents.get`, with its
  `requiredRevisionId`. Applied.

  The export:

  ```text
  - - [ ] Alpha task one  
  + - [ ] QQOURS Alpha task one  
  ```

- **an edit after the pilot's**: the pilot's batchUpdate puts `QQSECOND ` before `Alpha task one` with the
  `requiredRevisionId`; right after its answer and before any read, another batchUpdate puts `QQLATE ` at the start of
  the Doc. Applied. The other edit, sent after: applied.
  The revision id read after it is not the one in the reply.

  The export:

  ```text
  - Para before the block.
  + QQLATE Para before the block.
  - - [ ] QQOURS Alpha task one  
  + - [ ] QQOURS QQSECOND Alpha task one  
  ```


## Row 9: the literal form of a code block, a rule and a quote

PD-005 asks. Sent: The literal form of a new code block, of a rule and of a quote. On: PA-001, CB-001. Read: Export.
Decides: What each exports as and whether R5 reads it back as the file's unit.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [row-09.json](row-09.json).

The measurement shows:

- The literal form comes back as escaped text and never as the block. The four lines of a fenced code block put in as
  text export as ``\`\`\`python``, `qq \= 1`, `qq\_two \= 2`, `` \`\`\` ``: each backtick, the `=` and the `_` behind a
  backslash. A rule exports as `\---` and a quote as `\> QQ quoted line`.
- Each line was put in after one newline, so the export joins it to the paragraph before by a hard break (row 3):
  `Para before the block.` and the four lines of the code block are one block of five lines in the export, and
  `Para after the block.`, the rule and the quote one block of three. The same in both cases; the real code block of
  CB-001 exports beside it unchanged, as a fence.
- For R5: read as markdown, the export of a literal code block is a paragraph of text with hard breaks, not a code
  block; its words are the file's block's words and its fence marks. Whether the carry pairs that with the file's fenced
  unit is not measured here: it is a question for the simulation.

### The steps of row 9

**PA-001 literal blocks** (input from [cases.py](../cases.py), PA-001; the two runs agree byte for byte):

- **a code block**: the four lines of a fenced code block put in as four paragraphs of text after
  `Para before the block.`: ` ```python `, `qq = 1`, `qq_two = 2`, ` ``` `. Applied.

  The export:

  ```text
  - Para before the block.
  + Para before the block.  
  + \`\`\`python  
  + qq \= 1  
  + qq\_two \= 2  
  + \`\`\`
  ```

- **a rule**: `---` put in as a paragraph of text after `Para after the block.`. Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the block.  
  + \---
  ```

- **a quote**: `> QQ quoted line` put in as a paragraph of text at the end of the Doc. Applied.

  The export:

  ```text
  - \---
  + \---  
  + \> QQ quoted line
  ```


**CB-001 literal blocks** (input from [cases.py](../cases.py), CB-001; the two runs agree byte for byte):

- **a code block**: the four lines of a fenced code block put in as four paragraphs of text after
  `Para before the block.`: ` ```python `, `qq = 1`, `qq_two = 2`, ` ``` `. Applied.

  The export:

  ```text
  - Para before the block.
  + Para before the block.  
  + \`\`\`python  
  + qq \= 1  
  + qq\_two \= 2  
  + \`\`\`
  ```

- **a rule**: `---` put in as a paragraph of text after `Para after the block.`. Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the block.  
  + \---
  ```

- **a quote**: `> QQ quoted line` put in as a paragraph of text at the end of the Doc. Applied.

  The export:

  ```text
  - \---
  + \---  
  + \> QQ quoted line
  ```


## Row 10: a unit moved

PD-005 asks. Sent: A unit moved in the Doc: deleted and put in again elsewhere, a paragraph and a list item. On: PA-001,
LI-001, TL-001, FN-001. Read: Export. Decides: The move, which no recorded edit shows.

Measured: 4 measurements, each on two Docs; the two runs agree in all 4. The file is [row-10.json](row-10.json).

The measurement shows:

- A unit deleted and written again elsewhere was applied as one batch in all four cases. The paragraph and the list item
  come back at the new place with their words: the list exports as `- Beta item two`, `- Gamma item three`,
  `- Alpha item one`.
- The moved paragraph, written after one newline at the end of `Para after the block.`, is no block of its own in the
  export: `Para after the block.  ` and under it `Alpha line one beta line two`, joined by a hard break, as in row 3.
  Where it stood, the two empty paragraphs that were around it are left.
- **A ticked item moved this way loses its tick**: `- [ ] Beta task two` at the new place, since the item written again
  is a new paragraph (row 12).
- A paragraph with a footnote: deleting the paragraph deletes its footnote, and `createFootnote` in the same batch makes
  a new, empty one in the text written again (`[^1]:` and two spaces). After the second batch the export ends
  `[^1]:  The beta footnote text.`, with two spaces where the first import had one, and the Doc holds one footnote.

### The steps of row 10

**PA-001 paragraph moved** (input from [cases.py](../cases.py), PA-001; the two runs agree byte for byte):

- **move**: the paragraph that holds `Alpha line one` deleted and written again after `Para after the block.`, in one
  batch. Applied.

  The export:

  ```text
  + Para after the block.  
  - 
  - Para after the block.
  ```


**LI-001 item moved** (input from [cases.py](../cases.py), LI-001; the two runs agree byte for byte):

- **move**: the item `Alpha item one` deleted and written again after `Gamma item three`, in one batch. Applied.

  The export:

  ```text
  - - Alpha item one  
  - - Gamma item three
  + - Gamma item three  
  + - Alpha item one
  ```


**TL-001 ticked item moved** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for byte):

- **move**: the ticked item `Beta task two` deleted and written again after `Gamma task three`, in one batch, with no
  `[x]` as text. Applied.

  The export:

  ```text
  - - [x] Beta task two  
  - - [ ] Gamma task three
  + - [ ] Gamma task three  
  + - [ ] Beta task two
  ```


**FN-001 paragraph moved** (input from [cases.py](../cases.py), FN-001; the two runs agree byte for byte):

- **move**: the paragraph that holds the footnote's mark deleted, its text written again after `Para after the block.`
  and `createFootnote` sent for the place the mark had in it, in one batch. Applied, with the reply
  `{"createFootnote": {"footnoteId": "OBJECT_2"}}`.

  The export:

  ```text
  + Para after the block.  
  - Para after the block.
  - 
  - [^1]: The beta footnote text.
  + [^1]:  
  ```

- **its text**: `The beta footnote text.` put into the new footnote by `insertText`, in a second batch. Applied.

  The export:

  ```text
  - [^1]:  
  + [^1]:  The beta footnote text.
  ```


## Row 11: text that needs an escape

PD-005 asks. Sent: Text put in the Doc that needs an escape in the file: `*a*`, `_b_`, `[x]`, a backtick. On: PA-001,
EN-002. Read: Export. Decides: How the export escapes it, and that the carry writes it escaped.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [row-11.json](row-11.json).

The measurement shows:

- Text put into a line that would be markup comes back with a backslash before each such character:
  ``QQ *a* _b_ [x] `c` QQ`` exports as ``QQ \*a\* \_b\_ \[x\] \`c\` QQ``, in both cases.
- At the start of a paragraph the export escapes what would open a block: `\[x\] QQbox`, `\# QQhash`, `\- QQdash`,
  `1\. QQone`, `\+ QQplus`. The five paragraphs, each put in after one newline, are joined to `Para after the block.` by
  hard breaks (row 3).
- The escapes EN-002's file holds come back as the file has them: the export's line is the file's line,
  ``A line with alpha \*star\* \_under\_ \# \[x\] \\ \` end.``, before and after the text was put in behind it.

### The steps of row 11

**PA-001 text that needs an escape** (input from [cases.py](../cases.py), PA-001; the two runs agree byte for byte):

- **inside a line**: ` QQ *a* _b_ [x] `c` QQ` put in as text right after `beta line two`. Applied.

  The export:

  ```text
  - Alpha line one beta line two
  + Alpha line one beta line two QQ \*a\* \_b\_ \[x\] \`c\` QQ
  ```

- **at the start of a line**: five paragraphs of text put in at the end of the Doc: `[x] QQbox`, `# QQhash`, `- QQdash`,
  `1. QQone`, `+ QQplus`. Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the block.  
  + \[x\] QQbox  
  + \# QQhash  
  + \- QQdash  
  + 1\. QQone  
  + \+ QQplus
  ```


**EN-002 text that needs an escape** (input from [cases.py](../cases.py), EN-002; the two runs agree byte for byte):

- **inside a line**: ` QQ *a* _b_ [x] `c` QQ` put in as text right after `end.`. Applied.

  The export:

  ```text
  - A line with alpha \*star\* \_under\_ \# \[x\] \\ \` end.
  + A line with alpha \*star\* \_under\_ \# \[x\] \\ \` end. QQ \*a\* \_b\_ \[x\] \`c\` QQ
  ```

- **at the start of a line**: five paragraphs of text put in at the end of the Doc: `[x] QQbox`, `# QQhash`, `- QQdash`,
  `1. QQone`, `+ QQplus`. Applied.

  The export:

  ```text
  - Para after the block.
  + Para after the block.  
  + \[x\] QQbox  
  + \# QQhash  
  + \- QQdash  
  + 1\. QQone  
  + \+ QQplus
  ```


## Row 12: what a ticked item keeps and passes on

Not a row of PD-005's table; added by the pilot: rows 1, 2 and 6 cannot say whether a request leaves a real tick as it
is, and R6 writes text inside ticked items and new items beside them. Sent: The tabs form of `documents.get`; a newline
at the end and at the start of a ticked item; its text changed; `createParagraphBullets` on it. On: TL-001. Read:
Export, `documents.get`. It answers: Whether any field shows a box's state, and what each request does to a real tick.

Measured: 4 measurements, each on two Docs; the two runs agree in all 4. The file is [row-12.json](row-12.json).

The measurement shows:

- No field shows a box's state. In `documents.get` as md2gdoc asks for it and in its tabs form (`includeTabsContent`),
  the ticked item and the two open ones of TL-001 are the same in every field but their text and their indexes: each has
  the bullet `{"listId": "LIST_1", "textStyle": {}}`, and the list's glyph type is `GLYPH_TYPE_UNSPECIFIED`. The tabs
  form holds `body` and `lists` and nothing more for the tab.
- A real tick stays through a text change: a word changed in the ticked item exports as `- [x] QQBETA task two`, and its
  whole text deleted and written again as `- [x] QQWHOLE new text`. A new item made by a newline is an open box
  whichever side of the ticked item it is put: `- [ ] QQAFTER` after it, `- [ ] QQBEFORE` before it, and the ticked item
  stays ticked.
- `createParagraphBullets` with `BULLET_CHECKBOX` over a ticked item leaves it ticked and leaves `documents.get` the
  same in every field, and the export then gives the item struck: `- [x] ~~Beta task two~~`, where it was
  `- [x] Beta task two`. So the export can show a strikethrough that `documents.get` does not hold.
- **An untick can be written by requests.** `deleteParagraphBullets` and then `createParagraphBullets` with
  `BULLET_CHECKBOX` over a ticked item, in one batch, leave it an open box at its place: `- [ ] Beta task two` (TL-001,
  after the step above), `- [x] Alpha task one` became `- [ ] Alpha task one` (TL-003), `- [x] Beta` became `- [ ] Beta`
  (one-word). The bullet's own text style gains `{"underline": false}`; the read 15 seconds later is the same.
- What it does to the list: the export gives the items as one list, as before. In `documents.get` the unticked item is
  alone in a list of its own, a second list id, where the pair was sent on a Doc as imported (TL-003, the one-word
  list); it stayed in the list it was in where `createParagraphBullets` alone had been sent over it first (TL-001).

### The steps of row 12

**TL-001 after a ticked item** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for byte):

- **the tabs form**: nothing written: `documents.get` asked for with `includeTabsContent`, to see whether that form
  holds a box's state.
  The export and the Doc's paragraphs are as before.
- **a new item after it**: `QQAFTER` put in after a newline at the end of the ticked item `Beta task two`. Applied.

  The export:

  ```text
  + - [ ] QQAFTER  
  ```

  The Doc's paragraphs:

  ```text
  + bullet(GLYPH_TYPE_UNSPECIFIED) "QQAFTER\n"
  ```

- **a word changed in it**: `Beta` in the ticked item deleted and `QQBETA` put in. Applied.

  The export:

  ```text
  - - [x] Beta task two  
  + - [x] QQBETA task two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "QQBETA task two\n"
  ```

- **all its text changed**: the whole text of the ticked item, its newline left, deleted and `QQWHOLE new text` put in.
  Applied.

  The export:

  ```text
  - - [x] QQBETA task two  
  + - [x] QQWHOLE new text  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "QQBETA task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED) "QQWHOLE new text\n"
  ```


**TL-001 before a ticked item** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for byte):

- **a new item before it**: `QQBEFORE` and a newline put in at the start of the ticked item `Beta task two`. Applied.

  The export:

  ```text
  + - [ ] QQBEFORE  
  ```

  The Doc's paragraphs:

  ```text
  + bullet(GLYPH_TYPE_UNSPECIFIED) "QQBEFORE\n"
  ```

- **createParagraphBullets on it**: `createParagraphBullets` with `BULLET_CHECKBOX` over the item `Beta task two`.
  Applied.

  The export:

  ```text
  - - [x] Beta task two  
  + - [x] ~~Beta task two~~  
  ```

- **its bullet taken off and made again**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_CHECKBOX`, over the item `Beta task two`, in one batch. Applied.

  The export:

  ```text
  - - [x] ~~Beta task two~~  
  + - [ ] Beta task two  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta task two\n"
  ```


**TL-003 untick by requests** (input from [cases.py](../cases.py), TL-003; the two runs agree byte for byte):

- **its bullet taken off and made again**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_CHECKBOX`, over the ticked item `Alpha task one`, in one batch. Applied.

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

**one-word untick by requests** (input from [pilot.py](../pilot.py): no case of [cases.py](../cases.py) holds such a
list; the two runs agree byte for byte):

- **its bullet taken off and made again**: `deleteParagraphBullets`, then `createParagraphBullets` with
  `BULLET_CHECKBOX`, over the ticked item `Beta`, in one batch. Applied.

  The export:

  ```text
  - - [x] Beta  
  + - [ ] Beta  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Beta\n"
  ```

- **later**: nothing written: a wait of 15 seconds, then the reads again, as a second sync would read.
  The export and the Doc's paragraphs are as before; the revision id is the one read before the wait.

## Row 13: a tick by requests, from a ticked item

Not a row of PD-005's table; added by the pilot: the one way the request reference leaves open for a real tick with no
whole replace: a paragraph made out of a ticked one. Sent: The open item's text written by a newline put into the ticked
item, and the open item deleted. On: TL-001. Read: Export. It answers: Whether a real tick can be written by requests.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [row-13.json](row-13.json).

The measurement shows:

- No request of the pilot made a tick. The open item's text written into the ticked item's paragraph by a newline is an
  open box on either side of it: written after it the list exports as `- [x] Beta task two`, `- [ ] Alpha task one`,
  `- [ ] Gamma task three`; written before it, the export and the Doc's paragraphs are those of before the step, so the
  tick stayed with `Beta task two`.
- With rows 12 and 14 this is every candidate the request reference offers (read 2026-12-07; it has
  `createParagraphBullets` with the preset `BULLET_CHECKBOX` and no word of a checked state): text, a text style, a
  paragraph out of a ticked one, a bullet made or made again. A box can be opened by requests and not ticked; a tick in
  the Doc comes from `files.create`, `files.update` or a person.

### The steps of row 13

**TL-001 written after the ticked item** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for byte):

- **tick by requests**: `Alpha task one` written after a newline at the end of the ticked item `Beta task two`, and the
  open item `Alpha task one` deleted, in one batch. Applied.

  The export:

  ```text
  + - [x] Beta task two  
  - - [x] Beta task two  
  ```

  The Doc's paragraphs:

  ```text
  + bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Beta task two\n"
  ```


**TL-001 written before the ticked item** (input from [cases.py](../cases.py), TL-001; the two runs agree byte for
byte):

- **tick by requests**: `Alpha task one` and a newline written at the start of the ticked item `Beta task two`, and the
  open item `Alpha task one` deleted, in one batch. Applied.
  The export and the Doc's paragraphs are as before.

## Row 14: a new box by createParagraphBullets

Not a row of PD-005's table; added by the pilot: a new task item in the file needs a box in the Doc, and the table has
no row for it. Sent: `createParagraphBullets` with `BULLET_CHECKBOX`. On: LI-001. Read: Export, `documents.get`. It
answers: Whether a new open box can be written by a request.

Measured: 2 measurements, each on two Docs; the two runs agree in all 2. The file is [row-14.json](row-14.json).

The measurement shows:

- A new open box can be written by a request: `createParagraphBullets` with `BULLET_CHECKBOX` over a paragraph exports
  it as `- [ ] Para after the block.`. Sent over one item of a bullet list it made boxes of all three items of that
  list, not of the one in its range: `- [ ] Alpha item one`, `- [ ] Beta item two`, `- [ ] Gamma item three`.
- An item struck in a list made that way exports as `- [ ] ~~Alpha item one~~`: an open box, as in row 2.

### The steps of row 14

**LI-001 a box by createParagraphBullets** (input from [cases.py](../cases.py), LI-001; the two runs agree byte for
byte):

- **on a bullet item**: `createParagraphBullets` with `BULLET_CHECKBOX` over the bullet item `Alpha item one`. Applied.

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

- **on a paragraph**: `createParagraphBullets` with `BULLET_CHECKBOX` over the paragraph `Para after the block.`.
  Applied.

  The export:

  ```text
  - Para after the block.
  + - [ ] Para after the block.
  ```

  The Doc's paragraphs:

  ```text
  - "Para after the block.\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"underline": false}) "Para after the block.\n"
  ```


**LI-001 strikethrough in a list made by createParagraphBullets** (input from [cases.py](../cases.py), LI-001; the two
runs agree byte for byte):

- **boxes on the three items**: `createParagraphBullets` with `BULLET_CHECKBOX` over the three items of the list.
  Applied.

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

- **strike an item**: strikethrough over the item `Alpha item one` with the newline that ends it. Applied.

  The export:

  ```text
  - - [ ] Alpha item one  
  + - [ ] ~~Alpha item one~~  
  ```

  The Doc's paragraphs:

  ```text
  - bullet(GLYPH_TYPE_UNSPECIFIED) "Alpha item one\n"
  + bullet(GLYPH_TYPE_UNSPECIFIED, {"strikethrough": true}) {strikethrough}"Alpha item one\n"
  ```
