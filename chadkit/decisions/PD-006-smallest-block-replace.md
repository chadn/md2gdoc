---
status: accepted
date: 2026-12-12
---

# PD-006 - An edit that cannot be written in place rewrites the smallest block that holds it, not the whole gdoc

Related: PG-04, PD-005, PT-062, PT-063, PT-066, PT-074, PLR-20261203-01, PLR-20261211-06, PLR-20261211-07,
PLR-20261212-01, PLR-20261221-03

## Context and problem

Release 0.2.0's goal ([chadkit/work/PT-062.md](../work/PT-062.md), Updated Goal): a sync, push or pull never
replaces the whole gdoc, and changes formatting only in and around an edit. PD-005 R6 writes an md edit, for a state
file of rules 2, by requests, else the literal form, else the whole replace; `WHOLE` in [md2gdoc.py](../../md2gdoc.py)
lists every reason for the last. Of the 1,812 recorded md edits run on the model of a gdoc with no footer, 540 end in
a whole replace ([tests/test-misses.md](../../tests/test-misses.md), rows M1 to M6). A whole replace shows in the
gdoc's version history as everything changed, so the history cannot show what the edit changed (PLR-20261203-01),
and it moves every comment off its words.

Chad's rule, PLR-20261211-06: "when an edit cannot be written in place, md2gdoc replaces the smallest block that holds
it (the list, the table, the code block), never the whole gdoc". The footer is never deleted; a gdoc that lost its
footer stops the sync (PT-074, after 0.2.0).

Drive's markdown import, the only way Google turns markdown into a gdoc, takes a whole file, and the Docs API has no
request that copies content from one document to another. So a block can only be rewritten by `batchUpdate` requests.

## Considered options

1. **Block rewrite by requests, then a refusal.** An edit is written in place where a proven request writes it; else its
   block is rewritten by requests; else, for what no request can make (a new block, a tick), the literal form; else the
   sync refuses, writing nothing.
2. **Option 1 with the whole replace kept as a last resort.**
3. **A refusal wherever the whole replace stands today** (`edits_only` for every user).
4. **Import the block into a scratch gdoc and copy its structure across by requests.**

## Decision

Option 1.

- Option 2 breaks the goal's first sentence, and a last resort that always works hides every hole; the session's
  judgement is that M1 (206 edits, requests no recorded case proves) grew because nothing refused it.
- Option 3 refuses 540 recorded edits, against "carries every content edit".
- Option 4 still cannot make what requests cannot (a code block's marks, a ticked box, a rule), costs a Drive create
  and trash and two reads per push, and copies the user's text into a second file. It is used once, as a check in the
  live run of the plan: a rewritten block compared with Google's own import of it.

**The order** for an md edit, a state file of rules 2: requests in place, then the *block rewrite*, then the literal
form, then a refusal.

**A block** is the smallest run of units that holds the edit: one list (every item of it), one table, one code block,
or a run of paragraphs and headings between two units the edit leaves as they were; a heading the edit does not
change is never inside a block. The footer, added or taken away
by `footer` in the state file, is a block of its own at the gdoc's end. Where a block holds what one batch cannot
write again (a ticked box, an image whose source is not `https`, a footnote, whose text needs a second batch, a
suggestion), the block shrinks to the run that leaves it out, or the sync refuses.

**The rewrite** is one `batchUpdate`, which Google applies whole or not at all, with `requiredRevisionId`, so a gdoc
changed since the read refuses it:

1. Delete the block's text from its first paragraph's start to just before its last paragraph's newline, never a
   paragraph break at its edge. A block last in a gdoc with no footer leaves its last paragraph empty, which fixes M3
   for the gdocs whose owner chose no footer.
2. Insert the new text there.
3. Set each paragraph's named style and bullets explicitly.
4. Set each text style field explicitly, off as well as on.

**Amended 2026-12-12, by the live run (PT-066 plan steps 5 and 6):** Google drops U+E907 from `insertText`, so no
request makes a code block. A code block in a block keeps the gdoc's two marks and has its lines written between them
(PD-005 R6); a new code block or a changed language is a refusal until the literal form is built. A block deleted
whole also deletes the empty paragraphs around it that Google's import of the md would not hold, the one place a
paragraph break at a block's edge is deleted; where no such delete gives the import's count (between two code
blocks, before a heading, a first unit deleted ahead of a paragraph) it is a refusal; a block last in a gdoc keeps
one empty last paragraph, as above.

**Amended 2026-12-12, as built (PT-066 plan step 7):** a new code block, rule or quote right after a plain paragraph
of one line is written in its literal form in place (PD-005 R6), so it is no refusal there; elsewhere, and a changed
code language, it stays a refusal. A block that holds a literal, or stands beside one, is refused too: no request
beside the hard breaks that join it to its paragraph is measured (hole W6).

**Amended 2026-12-15, by the second live run (PT-066 plan step 6's remainder):**

- A flat list's changed items are rewritten inside their list, the items the edit left alone not touched; so a block
  that is a list is not every item of it where the items' requests are proven. A list is rewritten whole otherwise.
- Every write, in place or by a rewrite, passes one check over the whole batch and the gdoc it would leave
  (`_formatting_lost`); nothing is sent that did not pass it. A word or paragraph with formatting a person set counts as
  deleted only where that is sure: nothing is put in at its place and its text is in nothing the batch puts in. Else
  every place it may stand has its formatting, or the write is a refusal, since the goal allows a change of formatting
  only in and around an edit. A new paragraph or item that would take such formatting is a refusal too, unless most
  of the body text beside it has it, headings aside, as in a gdoc of one font. In a code block only the font, the
  size, the colours and the paragraph's own style are Google's; a highlight there is a person's.
  Limits, where two texts cannot tell: a formatted word both moved and changed in one edit reads as deleted (refused
  since 2026-12-17 where the gdoc held the word once, below), and a
  plain paragraph moved and changed can take formatting; which of several equal words is which, where their places do
  not say. And by choice: a paragraph's formatting is followed only to where most of its words went, so a small piece
  split off may lose it; at the gdoc's end, or beside a list's one item, a new one may take its one neighbour's. A new
  heading in a gdoc of one font, size or colour is written without it, not refused (the third live run). A new
  paragraph takes what most of the characters beside it have: between a title and centred lines it is centred, though
  body text follows further down, and beside mostly highlighted paragraphs or items it is highlighted whole.
- In a rewrite a colour is put back, and passes to the one word that replaces the coloured one, as in place; a
  highlight, a size, a font or a paragraph's formatting has no request proven to put it back. A code span written again
  gets the green Google's import gives, in place too, but for a span that is its paragraph's whole text, whose request
  is not proven; it goes when the code font is taken off, in place only where the reset takes nothing else off. That
  green is never read as a colour a person set, so a person's own use of exactly it can be lost or spread. Until
  2026-12-17: since then the green is put right and checked, and a span that is its paragraph's whole text gets it
  (the amendment of that date, below). Words typed
  beside or over formatted ones may take their formatting, as in the editor.
- Steps 3 and 4 of the rewrite leave out a request that would change nothing: a named style, a bullet, an indent or a
  word's style the paragraph written into does not have.
- A table is made between two plain paragraphs, its cells of plain or bold words, and deleted whole; any other
  change of a table's rows by a rewrite is a refusal.
- A shape of the live run is admitted by the rule in [chadkit/work/PT-066.md](../work/PT-066.md), "Decided, for the
  build that takes it", held by `stage_rule` of [tests/test_docmodel.py](../../tests/test_docmodel.py).
- Beside a literal, the md edits PD-005 R6 names as built are written; the rest stays refused.

**Amended 2026-12-15, as built (PT-066, step 1 of the plan of 2026-12-15): a table's rows.** The bullet above that makes
any other change of a table's rows a refusal no longer holds:

- A row put in below a plain body row is `insertTableRow`, then its cells' words, the last cell first; a body row with a
  row under it is deleted by `deleteTableRow`. Each row the edit keeps stays the row it is, its cells untouched. The
  shapes: a row put in last and filled, and a row deleted, by the live run's W5 on two tables, both runs; a row put in
  alone above another by the record's TB-001 and TB-558 raw D36, with no live run of it filled.
- Where no such request is proven (a row under the header, or under a row whose words hold a style or formatting a new
  row could take, or the last row deleted), the row beside the change is written again with other words, in place, and
  the rows the change needs are put in or deleted next to it, so that the table is never made again.
- A cell's words changed where no smaller request is proven are deleted and written again in that cell, its row and
  every other cell kept; at 4c4d831 that was a refusal. A comment on a word of that cell is carried as in any block
  rewrite: written again by the user who syncs, on the same words; a comment in another cell stays where it is.
- Refused: a header row deleted, a table's only row, a row put in a table of none or of merged cells, or last under a
  row a new one could take a style from; a row of a whole cell of code, an image, a line break or a `|` in a code span;
  and a row deleted or given another row's words where it holds formatting set in the gdoc, on its words, its cells or
  itself, compared by value: a look every body row has the same is no reason. Every write, in place or by a rewrite,
  passes this check (`_rows_moved` beside `_rows_lost`): a kept row with a look of its own is refused where its new
  words hold more than half of another old row's words and more of them than of its own. A row that keeps all its
  words and takes all of another's is a tie, which only a rewrite's own check refuses (`_rewrite_rows`). Since
  2026-12-17 a table's only row deleted, a row put in last under a row of a style, and a row of a
  whole cell of code are written (the amendment of that date, below). A table
  md2gdoc made by `insertTable` is read as plain: its cells' line spacing and spacing mode are Google's (the live
  run's E2, `table made`).
- A row of more cells than the header is written as Google's import writes it, the extra cells left out (TB-007 raw);
  the md keeps them.

**Amended 2026-12-12, as built (PT-066 plan step 4):** a footer block whose rewrite is refused does not refuse the
sync: the rest of the change is written, the gdoc's footer is left as it is, and each push that writes a change warns
and tries again; refusing would stop every sync of a file whose config or state file says `footer: false`.

No other block's range reaches the footer: a range that would is a refusal. Comments anchored in the rewritten block are
carried as `write_doc()` carries them, for that block only. PD-005's closing check (every unit read after the write)
stays.

**A refusal** is exit 3, as `_refused` makes one: it names the block and the reason, writes nothing, and leaves the
state as it was. `misses.py` counts it as a miss, so the fix rows are driven to zero refusals, not only to zero
whole replaces.

**What stays a whole replace:**

- `--replace`, which a person types.
- Amended 2026-12-21 by Chad's ask (PLR-20261221-03): where the option `avoid_whole_replace` is false, a change
  that would end in `refused_block` is written by the whole replace instead, and the run says so. The default is
  true, which is this record's rule unchanged, and an `edits_only` md still refuses whatever the option says. It
  is Option 2 above, the last resort, brought back as a choice the user makes for all files in the config file or
  for one in its state file; the holes it would hide stay counted at the default, in
  [docs/limits.md](../../docs/limits.md).
- `init`'s footer write, on a gdoc seconds old, "no comment, no person on it yet" (`_init_b`).
- The take-over of a gdoc release 0.1.0 wrote (PD-005 R9), once per gdoc, announced; under `edits_only` it still
  waits for `--replace`. Release 0.1.0 replaced the whole gdoc wherever its edit path could not write a change.
  Amended 2026-12-28 (PT-089, PLR-20261224-03): where `avoid_whole_replace` is true, the default, it too is made
  only by a run given `--replace`; any other such run is refused, exit 3, nothing written, before release A's frozen
  paths run, but with the Docs API off (PD-005 R9's amendment of that date).
- A state file of rules 1: release A's frozen paths, which `init` makes when the Docs API is off and which a gdoc of
  release 0.1.0 runs until its take-over. Without the Docs API no request can be sent, so nothing else is possible.

The second and third are the session's call, not Chad's; he may override. The take-over is kept against the goal's
first sentence because a gdoc left on rules 1 has its whole replaced wherever release A's edit path cannot write a
change, push after push; one whole replace ends that.

**Each recipe is proven before it is used**, as PD-005 requires of every request: by a live run on Google (with a cap
and a ledger of the gdocs it made and trashed, the session's terms for PLR-20261212-01), then held by the model of a
gdoc ([tests/test_docmodel.py](../../tests/test_docmodel.py)). The session's choice, provisional until that live run
checks it: a request's character classes are proven apart from its position, so a proven insert of letters in a code
line proves letters in any code line. PD-005 R6 "Styles of new words" shows position decides an insert's inherited
style; step 4 of the recipe sets every style, which is why the choice is expected to hold. The fourth live run found
position to matter in one case, the tick an insert of several items spreads in a box (the amendment of 2026-12-17,
below).

**The looser proof rule, proposed 2026-12-15 (PLR-20261215-06; step 3 of "The plan of 2026-12-15" in
[chadkit/work/PT-066.md](../work/PT-066.md)), rejected 2026-12-17** by a bar set before its test (the amendment of
2026-12-17 below). `proven()` still sends a request only in a shape the record or a live run proved, position and all
(`proven_strictly()`); the looser rule stays in the code, off, behind `PROOF_RULE` in [md2gdoc.py](../../md2gdoc.py),
so one word turns it on.

- **The rule.** A request's shape is the seven fields `request_shapes` gives it: (1) the request's kind, (2) what it
  carries, (3) the kind of paragraph it acts on, (4) where in that paragraph (`start`, `end`, `inside`; for a range
  `part`, `text` or `paras`), (5) what stands right before it and (6) right after it (a character's class, or for a
  paragraph's own request the kind of the paragraph beside it), and (7) for a delete or a style, the class of what its
  range covers. Under the rule a request is sent where a shape the record or a live run proved matches it in fields 1 to
  3 and 7, whatever fields 4 to 6 say, the exceptions below aside, and the batch, applied to the model of a gdoc, passes
  the closing check and `_formatting_lost`. For an insert, field 2 is matched on its newlines and words (the first part
  `_insert_parts` gives), and each character class by `INSERT_CLASSES`. A shape `proven_strictly()` takes is sent.
  The exceptions, where field 4, 5 or 6 is part of what the request does: a range's extent in field 4 (`part`, `text` or
  `paras`) matches only the same extent, since a paragraph's whole text deleted empties it and a range across paragraphs
  joins them; a `createParagraphBullets` beside a list item (a list kind in field 5 or 6) is sent only in a proven
  shape, place and all, since Google adds the paragraph to a list of a matching preset right before it ([its
  reference](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/request))
  and the model does not; and an insert of a tab, a line break or a control character (`PLACED_CLASSES`) is sent only in
  a proven shape, place and all. A `createParagraphBullets` over a paragraph that is an item stays refused. What Google
  was seen to refuse or do otherwise stays refused, whatever the kind.
- **What it gives up.** The proof of position, fields 4 to 6: a request is sent on the model's word where neither the
  record nor a live run saw it there, the exceptions aside, and the model has been wrong before (Google refused a delete
  the model applied in the second live run).
- **What is measured, and what is not.** Measured 2026-12-16, before the rule was built, offline, on the model, by the
  real-edit replay
  ([tests/roundtrip/replay.py](../../tests/roundtrip/replay.py), PT-066, "Step 2 of the plan of 2026-12-15 built"),
  on this repository's md files up to 41584d2, relative links written as `https`: the rule refuses 194 of 342 commits
  replayed as whole syncs and 280 of 704 single edits, against 253 and 459 with `proven()` and 43 and 55 with
  `proven()` always true. What it refuses is mostly a shape no case proves, a refusal's first shape often not its
  last: run again with each refused shape allowed, 134 of the commits it refuses are written clean, 15 are written but
  lose formatting or fail the closing check, and 45 stay refused for what no shape writes, as a ticked box in a
  rewritten block or units that do not pair. With each rule's list of shapes proven, the rule writes 276 of the 342
  clean and `proven()` 263; with a list drawn from other commits, 256 and 219, 29 of the 256 sending a shape never
  tried (PT-066, "The step 3 list"). The extent of field 4 counts as well as field
  7: a style over a cell's whole text is proven over part of one alone. PD-006 does not itself say how a table's row or
  a shape like one seen refused or done otherwise is read: the replay holds a row to its proven shapes, and refuses a
  shape that matches a seen one in fields 1 to 3 and 7 (a range's extent too), so 56 proven shapes get no freedom of
  place; refusing only the very shapes seen, it refuses 3 commits fewer, 2 of them then losing formatting. Not
  measured: the rule on Google. Both readings, and the rule on Google, are in the amendment of 2026-12-17 below.
- **The code-span green.** `_formatting_lost` never reads a code span's green as a colour a person set (the amendment of
  2026-12-15 above). With `proven()` always true and relative links as `https`, on this repository's md files up to
  41584d2, 19 of the 704 single edits lose formatting on the model and the check passes all 19: 16 take the green off
  code spans, 2 put it on other words, 1 differs in another field (the count of 2026-12-15, over files read up to that
  day, was 20 of 708). The rule refuses 15 of the 18 green changes, each for another part of its change and never for
  the green; it writes 1 clean, 1 changing another field, and 1 that still puts the green on other words (PT-066, step
  2). With its list proven, 6 of the 342 whole commits change the green, 5 of them putting it on other words. Step 3
  fixed the green (the amendment of 2026-12-17, below).

**Amended 2026-12-17, as built (PT-066, step 3 of the plan of 2026-12-15): the looser rule tested and rejected; the
strict rule stays in force.** Chad may overrule it with one word, `PROOF_RULE = "looser"`. The run, item by item, is in
[chadkit/work/PT-066.md](../work/PT-066.md), "Step 3 of the plan of 2026-12-15 built".

- **What the run found.** G3 sent proven shapes in places no case had tried, each as the model. Of the batches sent,
  each compared with the model's batch applied to the gdoc Google gave before it, two came out otherwise than the
  model, and the rule as the replay read it refused both, since a row is held to its proven shapes and that insert was
  proven in no box; the second is a case where position mattered. Google's import of an md, which the run did not set
  out to measure, differed from the model's in G1, G5, G6, H3, H4 and J3, each named in
  [tests/roundtrip/live/README.md](../../tests/roundtrip/live/README.md) as "another gdoc and another export"; the
  model's import was not changed for them, and no request is judged by it. Of the requests:
  - a new table row's cells take the look of the first character of each cell of the row beside it, a link's aside
    (G4); md2gdoc now takes that look off the new words (`_row_takes`, `_fill`), as H2 measured;
  - text of two newlines or more put in at a ticked item's end leaves every new item but the last ticked, and put in
    at an item's start every piece but the first (G1, H1). Since step 4 of the plan md2gdoc puts each such item in by
    an insert of its own (below), and refuses two or more new units after a ticked one, an item among all but the
    last, only where another of those is no item or the last is neither an item nor a paragraph (`_new_units`). It
    puts nothing in at a ticked item's start: a new paragraph is put in before a plain paragraph alone
    (`_new_before`), and the block rewrite of a list that holds a ticked box is refused.
- **The looser rule as built for its test** (`refused_by_rule`, which `proven()` calls only with `PROOF_RULE`
  "looser"), read where the text above says less: "proven" is `SHAPES`; a table's row, `insertTableRow` or
  `deleteTableRow`, and an insert in a box are sent only in a shape of their own proven, place and all; the shapes
  Google was seen to refuse or do otherwise are `SEEN_OTHERWISE`, which
  [tests/test_docmodel.py](../../tests/test_docmodel.py) holds equal to the evidence and which takes in the shapes
  `stage_rule` keeps out by its `model` clause; and a shape that matches one of those in the fields the rule reads (1
  to 3 and 7, and the extent of field 4 but for an insert or a row) stays refused too, an insert only where it holds
  every class of character the seen one held.
- **The test and the outcome.** The bar, set before the test: keep the looser rule only if, with each file's own
  proofs left out, it writes at least 10 more of this repository's 342 whole commits clean than the strict rule, with no
  format lost or closing check failed the strict rule does not have (session 42c7e963-8d0c-4386-aaad-19bea2add5b3,
  the bar sent to the builder 2026-12-17 04:19 PST and the test's first result 05:40 PST;
  [chadkit/work/PT-066/holdout.py](../work/PT-066/holdout.py) repeats the bar afterwards). The looser rule wrote 204
  clean and lost formatting in 2, the strict one 171 and 1; of the 704 single edits 527 and 4 against 484 and 2. The
  first half was met, the second not, so the looser rule is rejected. Each formatting lost is a `-` list written again
  whose bullets become ➔. Split by time instead, later commits judged by the earlier ones' proofs, it wrote 90 whole
  commits clean against 78 and 244 edits against 230, none losing formatting. Run again on the code as landed, with the
  links of L1 below, the strict rule writes 172 whole commits clean with each file's own proofs left out and 79 split
  by time, against the 171 and 78 above, and nothing else changes; the bar is still not met.
- **Why that bar holds.** Position mattered on Google in one case, above, which only a guard the rule did not have
  catches. And the looser rule gains nothing a user of md2gdoc loses without knowing: a refusal writes nothing.
- **As built, strict,** on the 342 whole commits up to 41584d2, links as written, the real-edit replay writes 264
  clean (242 in place, 22 by a block rewrite) and refuses 76; the looser rule would write 272 (255 and 17) and refuse
  68, sending 19 shapes nothing proves in 13 commits. With step 4 built the strict rule writes 274 (254 and 20) and
  refuses 66.
- **Decided in the build:** a word the gdoc holds once carries its paragraph's formatting when it moves alone, else
  the write is refused; a formatted word moved and corrected in one edit, where the gdoc held it once and its paragraph
  is gone, is refused; new words in a header row take their bold from the words before them, and no bold is set on
  them again; a write that leaves two paragraphs of words side by side with no empty one between, which Google's
  export reads as one, is refused, a literal form aside; where words a person put after the footer stand in the gdoc,
  a block rewrite that reaches the footer is refused; a change of a unit that holds a code span opening or ending with
  a backtick is refused, since Google's export writes the span's fence against its words (CS-002 raw).
- **The code-span green** is put right: after the batch's own requests, the green goes on each code span that had it
  and comes off words that are not code (`_greens_mended`), and a batch that would still change it is refused
  (`_green_lost`). A person's own use of exactly that green on words that are not code is still not checked.
- **Links.** Google stores a target with no scheme with `http://` before it, and its export leaves that out only
  before `../` and `./`; an `#anchor` is kept as written (G5, H4). md2gdoc writes link targets of the forms a
  request was measured putting on (`TARGET_FORMS`, each with the item that measured it), and reads Google's form as the
  md's (`doc_target`), by the characters each part of a target was measured holding (L1, L2): `https://` and `http://`
  with a host of any case, an IPv4 host, `localhost`, a port and a user part, then a path, a query and a fragment of
  ASCII letters and digits, `- . _ ~`, the sub-delimiters, `:`, `@` and `%` escapes; an `#anchor`; a target with no
  scheme; and `mailto:` with one address or more and headers. A letter outside ASCII is sent escaped, in a host name
  in its `xn--` form. Any other is refused (`sendable_target`), such as another scheme, an empty target, `//host`, `?q`
  alone and an IPv6 host.
  A link to a heading by its id exports as `#slug`
  and adds `{#slug}` to the heading, which md2gdoc reads off where the gdoc's own text does not hold it
  (`anchors_dropped`); a batch that would delete such a link or put another over it is refused (`_inner_link_lost`).
- **Formatting in a cell.** A cell's paragraph formatting is checked as any paragraph's, but for its alignment, a
  person's only where its column's cells are not aligned alike, and what `insertTable` gives a cell it makes
  (`_cell_aside`).
- **Table rows**, amending the amendment of 2026-12-15 for them: a row put in under the header above body rows,
  last, or under a row of a style or code, a table's last rows or only row deleted, and a row of a whole cell of code
  are written by the row requests (G4, H2); a header row deleted, a table of merged cells, a row given another row's
  words that holds formatting set in the gdoc, and a row put in under a header that stands alone, which Google makes a
  second header row (H2), stay refused.
- **Ticked boxes, step 4 of the plan of 2026-12-15,** measured by the fifth live run's K1 to K4, both runs, each sync
  as the model but for an escape in K4's exports ([chadkit/work/PT-066.md](../work/PT-066.md), "Step 4 of the plan of
  2026-12-15 built"). Two or more tasks put in after a ticked one go in by one insert each, one newline and the task's
  words at the box's end, the last first, since Google ticks every item but the last of several in one insert (H1) and
  leaves the one item of a one-newline insert open (H1; K1 for 2, 3 and 8 such inserts in one batch, and K4). A task
  deleted between two others is written where `_inside_one_list` finds the paragraphs before and after it items of the
  same list, one kind, at the first level (K2, K4). A ticked box between two others is unticked by its bullet taken
  off and made again over its text (K3, with C5 and E1's TL-001 F24); pilot 12's TL-001 is not counted as evidence on
  that untick, since right before it the pilot sent a `createParagraphBullets` over the item that md2gdoc never sends,
  and Google then kept the item in its list where the model gives it one of its own (`NOT_MD2GDOC_S` in
  [tests/test_docmodel.py](../../tests/test_docmodel.py)). The insert of a new item at a box's end, sent by hand alone
  through stage 7, is proven by md2gdoc's own `sync` in K4. What stays refused, and waits in PT-076, is the rows marked
  refused in the table "Task lists: what works, what is refused" of [chadkit/work/PT-066.md](../work/PT-066.md).

**Supersedes in PD-005**, each section marked there: R6's last way, the whole replace, becomes the block rewrite and
then a refusal; "Every whole replace" keeps only the four above; the holes table's "until then the whole replace" for
W2, W3, W5, W6, W8 and W11 becomes "until then a refusal"; `edits_only` no longer changes how an edit is written, and
the config file's `replace` values (`tick`, `new_block`, `footnote`, `image`) go. PD-005's "a request is sent only in a
shape the record proves" stands, shapes proven by class apart from position, provisional until the live run, which
kept it (the amendment of 2026-12-17 above).

## Consequences

- The plan in [chadkit/work/PT-066.md](../work/PT-066.md) "Step 4: the plan for the fix rows" builds this, offline
  first. It decides PT-063's "No whole replace".
- Until a block's recipe is built, an edit that today ends in a whole replace is a refusal instead; a user meets
  more refusals during the build than before it.
- Carried comments are written again by the user whose token runs the sync, and only open ones are carried
  (`carry_comments`), as with the whole replace today, but only for the block.
- A nested list, a start number and a `+` marker may have no request that writes them; until a live run proves one,
  such an edit is a refusal, named.
- A rewritten list next to a list with the same preset can join it (live W4, W9); the recipe must keep them apart or
  refuse.
- A heading the edit changes is deleted and written again, and Google gives it a new link (`headingId` cannot be
  set by a request; the new id is expected, not measured), so a link to it breaks. This is what `edits_only` held
  off by refusing; it now holds for the edited heading only, as against every heading with a whole replace.
- A footer lost from a gdoc that had one is PT-074's, after 0.2.0.
