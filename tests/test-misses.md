# Where a sync misses the 0.2.0 goal

This page is for Chad, deciding what release 0.2.0 fixes. It holds every edit of the round-trip record, made in the gdoc
or in the md and synced with the commands a user runs, checked against the goal of release 0.2.0, in
[chadkit/work/PT-062.md](../chadkit/work/PT-062.md):

> A sync, push, or pull never replaces the whole gdoc. It carries every content edit across, md to gdoc or gdoc to md,
> however many round trips. It never changes text on its own, except the md2gdoc footer and markers, and changes
> formatting only in and around an edit. Where the other side cannot show an edit as is, such as a code block in the
> gdoc, a workaround carries it: a different form, same text.
>
> A content edit is just the change that happens on either the md or gdoc side before the sync, push, or pull.

A gdoc edit meets the goal when the edit reaches the md: the md after the sync reads as the gdoc after the edit, except
where the two already differed before it, and no md line outside the edited block changed.

An md edit meets the goal when the gdoc after the sync reads as the md after the edit, except where the two already
differed before it, and the sync wrote no whole replace, left the md as the edit left it and changed nothing in the gdoc
outside the edited block.

What this rests on:

- md2gdoc runs on a model of the gdoc, created with no footer, not on Google.
- The rule uses md2gdoc's own reading of markdown, so the tool partly judges itself.
- On the md edit side it cannot see colour, font, indent or comments in the gdoc.
- 355 edits were not run: the model of the gdoc does not export what Google exported (174); an image in the gdoc, which
  the model does not hold (82); the edit changed nothing in the gdoc (60); a footer in the case's md (39).
- The Edits column counts how many cases the record holds, not how often a person makes that edit.

| Edits | Run | Meet the goal | Miss the goal | of which `not seen` | Not run |
| --- | --- | --- | --- | --- | --- |
| gdoc edits | 2672 | 2087 | 585 | 395 | 265 |
| md edits | 1812 | 1294 | 518 | 0 | 90 |

Each row below is one kind of miss. Answer it in its Answer column: `fix`, `accept` or `low`. Answers are Chad's, given
in session 2026-12-11 (log records PLR-20261211-05 and -07 in [chadkit/log.md](../chadkit/log.md)), but M7's, the
session's, carried from M5, which held its edits until 2026-12-12; an empty cell is not answered yet. Rows are in the
order the session guesses Chad meets them, most often first, not by count. The detail at the end lists every kind of
missed edit under its row.

What happened:

- `not seen`: Google's export of the gdoc did not change with the edit, though the gdoc did, so md2gdoc had nothing to
  read
- `md not changed`: the md did not change, though Google's export of the gdoc did
- `md unexpected`: the md changed otherwise than the edit, or the sync after it was not quiet
- `conflict`: the sync stopped for a person to choose; the md holds both versions
- `refused`: the sync refused the edit and wrote nothing: md2gdoc wrote it neither in place nor by rewriting the block
  that holds it (PD-006), most often because the rewrite's requests are not proven until the live run of PT-066's plan
  step 5
- `stopped`: the sync refused, or stopped with an error

## md edits: each row is why an edit is not written in place

| Row | What causes it | What happened | Edits | Typical edit | Example | Answer |
| --- | --- | --- | --- | --- | --- | --- |
| M1 | md2gdoc will not send a request no recorded case has proven, and refuses the edit | `refused` | 207 | a line added after a line; a line deleted; a word changed | TH-001-F12 | fix |
| M2 | a hole the design names (PD-005, holes W2, W3, W5, W8): the first block of the gdoc, a block deleted between two it kept apart, a hard line break, a table or table row added or deleted, a nested or moved list item | `refused` | 140 | a line joined to whatever follows it; a line added after a line; everything in the md deleted | EF-516-F08 | fix |
| M3 | the md edit takes away the last paragraph of the gdoc; most often everything in the md deleted | `refused` | 77 | everything in the md deleted; a line joined to whatever follows it; a whole fenced code block deleted | TH-001-F41 | fix |
| M4a | a list change md2gdoc has no measured request for: a bullet made a number, a marker changed, a blank line between two items | `refused` | 19 | a bullet item made a numbered item; a bullet's marker changed from - to *; a line joined to whatever follows it | FT-001-F31 | fix |
| M4b | a change md2gdoc has no request for: a code block's language, white space, front matter | `refused` | 40 | a code block's language changed; a line joined to the next; a line added after a line | CB-027-F27 | low |
| M5 | the gdoc's paragraphs do not pair with its export | `refused` | 19 | a line added after a line; a word changed; everything in the md deleted | HT-003-F05 | fix |
| M6 | a new or moved code block, rule or quote: not built | `refused` | 7 | a new code block added at the end; a paragraph added after a paragraph | CB-024-F21 | fix |
| M7 | a footnote's mark or text changed, deleted or written beside: no request writes a footnote | `refused` | 9 | a line added after a line; a word changed; a line added after the last line | FN-001-F01 | fix |

## gdoc edits

| Row | Edit, and where | What happened | Edits | Example | Answer |
| --- | --- | --- | --- | --- | --- |
| G1 | a style applied inside a code block: bold, italic, strikethrough, link, font, colour | `not seen` | 293 | CB-362-D10 | low |
| G2 | everything in the gdoc deleted | `stopped` | 73 | TH-001-D44 | accept |
| G3 | a red text colour outside a code block, or a paragraph indented | `not seen` | 57 | TH-001-D29 | accept |
| G4 | the break between a paragraph and the block after it deleted | `not seen` | 45 | CB-016-D20 | low |
| G6 | a footnote made in the gdoc | `conflict` | 21 | TH-001-D41 | low |
| G7 | an edit in or beside HTML (an HTML block, a comment, or a paragraph that holds inline HTML), or inside front matter | `conflict` | 33 | HT-003-D20 | low |
| G9 | a conflict because md2gdoc could not place the gdoc's change in the md: any edit in lines the md writes with `&nbsp;`, which Google's export writes as spaces (CB-505); a line added in a table cell beside `\|` in a code span, which the export writes bare (TB-004); a line deleted that holds a footnote the md names, `[^named]` (FN-002) | `conflict` | 6 | TB-004-D03 | fix |
| G10 | any gdoc edit, where the md has mixed or old-Mac line ends | `md unexpected` | 8 | CB-316-D01 | accept |
| G12 | a page break or section break inserted | `md not changed` | 42 | TH-001-D42 | accept |
| G13 | a paragraph joined to the alert or quote after it, or a table cell split in two | `md not changed` | 6 | AL-001-D20 | low |
| G11 | a line added after a line of escaped characters: Google's export bolds the added line, the md does not | `md unexpected` | 1 | EN-004-D03 | low |

## Detail

Each missed edit by its kind and where it happens, with the row above it falls in.

### md edits

| Row | Detail id | Edit, and where | What happened | Edits | Example |
| --- | --- | --- | --- | --- | --- |
| M1 | m-6bf8c8 | a line added after a line inside a code block (code block cases) | `refused` | 42 | CB-114-F03 |
| M1 | m-c295b1 | a line deleted in a plain paragraph (code block, code span, table, thematic break cases) | `refused` | 31 | TH-001-F12 |
| M1 | m-f82eb8 | a paragraph of markup characters added (any case) | `refused` | 21 | TH-001-F29 |
| M1 | m-081f0e | a word changed in a link (link cases) | `refused` | 9 | LK-003-F01 |
| M1 | m-aa6e8d | a line added after a line in a link (link cases) | `refused` | 8 | LK-003-F03 |
| M1 | m-10599a | a line deleted inside a code block (code block cases) | `refused` | 7 | CB-014-F05 |
| M1 | m-9e9b00 | a line added after a line in a heading (heading cases) | `refused` | 6 | HD-001-F03 |
| M1 | m-98526b | a word changed in inline code (code span cases) | `refused` | 5 | CS-001-F01 |
| M1 | m-5e84a0 | a word changed in italic or bold text (emphasis cases) | `refused` | 5 | EM-556-F01 |
| M1 | m-385c32 | a line swapped with the next inside a code block (code block cases) | `refused` | 4 | CB-012-F37 |
| M1 | m-518bc5 | a paragraph moved to the end (code block, table, thematic break cases) | `refused` | 4 | TH-001-F38 |
| M1 | m-ea0b2d | a line added after a line in inline code (code span cases) | `refused` | 3 | CS-004-F03 |
| M1 | m-9329c8 | a line added after a line in struck-through text (strikethrough cases) | `refused` | 3 | ST-002-F03 |
| M1 | m-285ca8 | a word changed in struck-through text (strikethrough cases) | `refused` | 3 | ST-002-F01 |
| M1 | m-5c72b2 | a line added after a line in italic or bold text (emphasis cases) | `refused` | 2 | EM-556-F03 |
| M1 | m-152b1c | a line added after the last line inside a code block (code block cases) | `refused` | 2 | CB-013-F11 |
| M1 | m-353f3a | a line added after a line in a backslash escape (entities and escapes cases) | `refused` | 1 | EN-004-F03 |
| M1 | m-e84c30 | a line added after a line in a paragraph of mixed characters (text cases) | `refused` | 1 | TX-566-F03 |
| M1 | m-444ae3 | a line added after a line in a task item (task list cases) | `refused` | 1 | TL-517-F03 |
| M1 | m-798251 | a line added after a line in an entity (entities and escapes cases) | `refused` | 1 | EN-001-F03 |
| M1 | m-289f59 | a line added after a line in math (math cases) | `refused` | 1 | MA-001-F03 |
| M1 | m-76432e | a line deleted in a list item (list cases) | `refused` | 1 | LI-512-F05 |
| M1 | m-03e801 | a line swapped with the next in a block quote (block quote cases) | `refused` | 1 | BQ-001-F37 |
| M1 | m-c58ba0 | a paragraph added at the end of the md (footer cases) | `refused` | 1 | FT-563-F09 |
| M1 | m-e0f8ab | a word changed in a backslash escape (entities and escapes cases) | `refused` | 1 | EN-004-F01 |
| M1 | m-7bd116 | a word changed in a paragraph of mixed characters (text cases) | `refused` | 1 | TX-566-F01 |
| M1 | m-4b96d6 | a word changed in a task item (task list cases) | `refused` | 1 | TL-517-F01 |
| M1 | m-98b0fd | a word changed in inline HTML (HTML cases) | `refused` | 1 | HT-002-F01 |
| M1 | m-d2cdbb | a word changed in the line that holds the unit (code block cases) | `refused` | 1 | CB-019-F39 |
| M1 | m-24db35 | a line split in two inside a code block (code block cases) | `refused` | 7 | CB-013-F06 |
| M1 | m-068a49 | a line joined to the next inside a code block (code block cases) | `refused` | 6 | CB-012-F07 |
| M1 | m-e296eb | a paragraph made a list item (alert, block quote, code block, code span, emphasis, entities and escapes, front matter, footnote, heading, HTML, link, math, paragraph, strikethrough, table, thematic break, text cases) | `refused` | 18 | TH-001-F31 |
| M1 | m-46a53d | a ticked box unticked (task list cases) | `refused` | 3 | TL-001-F24 |
| M1 | m-6b2244 | a heading made one level lower (heading cases) | `refused` | 2 | HD-001-F32 |
| M1 | m-0aaa7d | a resolved box ticked (task list cases) | `refused` | 1 | TL-517-F26 |
| M1 | m-a04da1 | an open box made resolved (task list cases) | `refused` | 1 | TL-517-F25 |
| M1 | m-719880 | an open box ticked (task list cases) | `refused` | 1 | TL-517-F23 |
| M2 | m-94c821 | everything in the md deleted (code block, footer, heading, list, table, task list cases) | `refused` | 15 | CB-024-F41 |
| M2 | m-c3e5ed | a line added after a line in a table cell (table cases) | `refused` | 7 | TB-558-F03 |
| M2 | m-12798b | a paragraph added at the start of the md (code block, empty md, heading, HTML cases) | `refused` | 6 | EF-516-F08 |
| M2 | m-ae2730 | a paragraph added at the end of the md (code block, empty md, table cases) | `refused` | 5 | EF-516-F09 |
| M2 | m-27ddac | a line swapped with the next in a list item (any case) | `refused` | 4 | FT-001-F37 |
| M2 | m-b3673d | a line added after a line in a heading (heading cases) | `refused` | 3 | HD-560-F03 |
| M2 | m-d8cfcb | a line added after a line in a list item (list cases) | `refused` | 2 | LI-015-F03 |
| M2 | m-15574f | a line added after a line in a paragraph (paragraph cases) | `refused` | 2 | PA-003-F03 |
| M2 | m-97298a | a line added after a line in a task item (task list cases) | `refused` | 2 | TL-004-F03 |
| M2 | m-b36ec9 | a line added after a line in inline code (code span cases) | `refused` | 2 | CS-503-F03 |
| M2 | m-dbf2f3 | a line added after the last line in a table cell (table cases) | `refused` | 2 | TB-558-F11 |
| M2 | m-aa125e | a line deleted in a heading (heading cases) | `refused` | 2 | HD-001-F05 |
| M2 | m-0a0eb9 | a line deleted in a table cell (table cases) | `refused` | 2 | TB-558-F05 |
| M2 | m-f8f647 | a line swapped with the next in a table cell (table cases) | `refused` | 2 | TB-558-F37 |
| M2 | m-29ac3b | a line swapped with the next in a task item (task list cases) | `refused` | 2 | TL-001-F37 |
| M2 | m-b9f9f3 | a whole fenced code block deleted (code block cases) | `refused` | 2 | CB-024-F22 |
| M2 | m-20ece9 | a word changed in a paragraph (paragraph cases) | `refused` | 2 | PA-003-F01 |
| M2 | m-0e3ee6 | a line added after a line in HTML (HTML cases) | `refused` | 1 | HT-527-F03 |
| M2 | m-ae5d3c | a line added after a line in a backslash escape (entities and escapes cases) | `refused` | 1 | EN-007-F03 |
| M2 | m-f58cad | a line added after a line in an HTML comment (HTML cases) | `refused` | 1 | HT-003-F03 |
| M2 | m-0ec62e | a line added after the last line in a paragraph (paragraph cases) | `refused` | 1 | PA-002-F11 |
| M2 | m-d7d382 | a line added after the last line in inline code (code span cases) | `refused` | 1 | CS-503-F11 |
| M2 | m-fbb638 | a line deleted in a list item (list cases) | `refused` | 1 | LI-003-F05 |
| M2 | m-aa4127 | a line deleted in an HTML block (HTML cases) | `refused` | 1 | HT-001-F05 |
| M2 | m-5c0973 | a line deleted in inline code (code span cases) | `refused` | 1 | CS-503-F05 |
| M2 | m-fb1166 | a line deleted inside a code block (code block cases) | `refused` | 1 | CB-017-F05 |
| M2 | m-26ac3f | a line swapped with the next in a heading (heading cases) | `refused` | 1 | HD-002-F37 |
| M2 | m-18e651 | a line swapped with the next in inline code (code span cases) | `refused` | 1 | CS-503-F37 |
| M2 | m-150a05 | a paragraph added after a paragraph (code block cases) | `refused` | 1 | CB-032-F04 |
| M2 | m-c9bbb7 | a paragraph moved to the end (front matter cases) | `refused` | 1 | FM-001-F38 |
| M2 | m-c1ba0d | a word changed in a backslash escape (entities and escapes cases) | `refused` | 1 | EN-007-F01 |
| M2 | m-603cc5 | a word changed in inline code (code span cases) | `refused` | 1 | CS-503-F01 |
| M2 | m-363eb5 | a line joined to whatever follows it in a plain paragraph (code block, code span, emphasis, entities and escapes, footer, heading, HTML, list, link, math, paragraph, strikethrough, table, thematic break, task list, text cases) | `refused` | 42 | TH-001-F15 |
| M2 | m-399cf0 | a line joined to the next in a list item (any case) | `refused` | 4 | FT-001-F07 |
| M2 | m-b7346a | a line joined to the next in a table cell (table cases) | `refused` | 2 | TB-558-F07 |
| M2 | m-5d9230 | a line joined to the next in a task item (task list cases) | `refused` | 2 | TL-001-F07 |
| M2 | m-63c837 | a line split in two in a heading (heading cases) | `refused` | 2 | HD-001-F06 |
| M2 | m-35873c | a line split in two in a table cell (table cases) | `refused` | 2 | TB-558-F06 |
| M2 | m-8423a9 | a line joined to the next in a heading (heading cases) | `refused` | 1 | HD-002-F07 |
| M2 | m-93207c | the last item indented one level (any case) | `refused` | 4 | FT-001-F35 |
| M2 | m-b78b80 | the last item indented one level (task list cases) | `refused` | 2 | TL-001-F35 |
| M2 | m-9b3fc8 | a nested item moved out one level (list cases) | `refused` | 1 | LI-512-F36 |
| M2 | m-cb142c | a ticked box unticked (task list cases) | `refused` | 1 | TL-002-F24 |
| M3 | m-c74c79 | everything in the md deleted (alert, block quote, code block, code span, emphasis, entities and escapes, footer, HTML, list, link, math, paragraph, strikethrough, thematic break, text cases) | `refused` | 54 | TH-001-F41 |
| M3 | m-e891f5 | a whole fenced code block deleted (code block cases) | `refused` | 2 | CB-030-F22 |
| M3 | m-06c466 | a line deleted in a plain paragraph (code block cases) | `refused` | 1 | CB-029-F12 |
| M3 | m-490330 | a line joined to whatever follows it in a plain paragraph (code block, front matter, HTML cases) | `refused` | 20 | CB-016-F15 |
| M4a | m-8b7603 | a line added after a line in a list item (list cases) | `refused` | 2 | LI-014-F03 |
| M4a | m-4bc9f6 | a line deleted in a list item (list cases) | `refused` | 2 | LI-002-F05 |
| M4a | m-94b237 | a line swapped with the next in a list item (list cases) | `refused` | 1 | LI-002-F37 |
| M4a | m-13f4af | a line joined to whatever follows it in a plain paragraph (code block, list cases) | `refused` | 3 | CB-019-F15 |
| M4a | m-cbfe99 | a bullet item made a numbered item (any case) | `refused` | 4 | FT-001-F33 |
| M4a | m-8a35e0 | a bullet's marker changed from - to * in a list item (any case) | `refused` | 4 | FT-001-F34 |
| M4a | m-030767 | a paragraph made a list item (footer, list, task list cases) | `refused` | 3 | FT-001-F31 |
| M4b | m-53bef4 | a line added after a line in a paragraph of mixed characters (text cases) | `refused` | 1 | TX-002-F03 |
| M4b | m-4bc607 | a line added after a line in front matter (front matter cases) | `refused` | 1 | FM-001-F03 |
| M4b | m-176605 | a line added after the last line in front matter (front matter cases) | `refused` | 1 | FM-001-F11 |
| M4b | m-b50618 | a line deleted in front matter (front matter cases) | `refused` | 1 | FM-001-F05 |
| M4b | m-6e29a0 | a line swapped with the next in front matter (front matter cases) | `refused` | 1 | FM-001-F37 |
| M4b | m-a5d9a0 | a word changed in front matter (front matter cases) | `refused` | 1 | FM-001-F01 |
| M4b | m-e51139 | a line split in two in inline code (code span cases) | `refused` | 2 | CS-001-F06 |
| M4b | m-92b842 | a line joined to the next in a list item (list cases) | `refused` | 1 | LI-512-F07 |
| M4b | m-f30e54 | a line joined to the next in a paragraph (paragraph cases) | `refused` | 1 | PA-002-F07 |
| M4b | m-b30956 | a line joined to the next in front matter (front matter cases) | `refused` | 1 | FM-001-F07 |
| M4b | m-61fe80 | a line joined to the next in inline code (code span cases) | `refused` | 1 | CS-503-F07 |
| M4b | m-83d9ad | a line joined to whatever follows it in a plain paragraph (code block cases) | `refused` | 1 | CB-030-F15 |
| M4b | m-9dc96a | a code block's language changed (code block cases) | `refused` | 27 | CB-027-F27 |
| M5 | m-9b8019 | everything in the md deleted (front matter, HTML cases) | `refused` | 3 | HT-003-F41 |
| M5 | m-91a237 | a line added after a line inside a code block (code block cases) | `refused` | 2 | CB-567-F03 |
| M5 | m-19054e | a word changed inside a code block (code block cases) | `refused` | 2 | CB-567-F01 |
| M5 | m-9bad81 | a line added after a line in HTML (HTML cases) | `refused` | 1 | HT-557-F03 |
| M5 | m-e1a09c | a line added after a line in a table cell (table cases) | `refused` | 1 | TB-004-F03 |
| M5 | m-ef7b29 | a line added after a line in an HTML block (HTML cases) | `refused` | 1 | HT-006-F03 |
| M5 | m-2f9e18 | a line added after a line in inline HTML (HTML cases) | `refused` | 1 | HT-005-F03 |
| M5 | m-5b844c | a line deleted in HTML (HTML cases) | `refused` | 1 | HT-527-F05 |
| M5 | m-8d5d44 | a line deleted in an HTML comment (HTML cases) | `refused` | 1 | HT-003-F05 |
| M5 | m-a0ea56 | a paragraph added at the start of the md (front matter cases) | `refused` | 1 | FM-001-F08 |
| M5 | m-a6af85 | a word changed in HTML (HTML cases) | `refused` | 1 | HT-557-F01 |
| M5 | m-44b58e | a word changed in a table cell (table cases) | `refused` | 1 | TB-004-F01 |
| M5 | m-fe7cc6 | a word changed in an HTML block (HTML cases) | `refused` | 1 | HT-006-F01 |
| M5 | m-687e78 | a word changed in inline HTML (HTML cases) | `refused` | 1 | HT-005-F01 |
| M5 | m-98fa41 | a line joined to whatever follows it in a plain paragraph (HTML cases) | `refused` | 1 | HT-003-F15 |
| M6 | m-d4ab0c | a new code block added at the end (code block cases) | `refused` | 6 | CB-024-F21 |
| M6 | m-2becbd | a paragraph added after a paragraph (code block cases) | `refused` | 1 | CB-022-F04 |
| M7 | m-b8af15 | a line added after a line in a footnote (footnote cases) | `refused` | 2 | FN-001-F03 |
| M7 | m-33c865 | a word changed in a footnote (footnote cases) | `refused` | 2 | FN-001-F01 |
| M7 | m-faa20d | a line added after the last line in a footnote (footnote cases) | `refused` | 1 | FN-001-F11 |
| M7 | m-87c315 | a line deleted in a footnote (footnote cases) | `refused` | 1 | FN-001-F05 |
| M7 | m-7721c6 | a word of the footnote's text changed (footnote cases) | `refused` | 1 | FN-001-F93 |
| M7 | m-e70fbb | everything in the md deleted (footnote cases) | `refused` | 1 | FN-001-F41 |
| M7 | m-699b1d | a line joined to whatever follows it in a plain paragraph (footnote cases) | `refused` | 1 | FN-001-F15 |

### gdoc edits

| Row | Detail id | Edit, and where | What happened | Edits | Example |
| --- | --- | --- | --- | --- | --- |
| G1 | g-9c3183 | bold applied inside a code block (any case) | `not seen` | 152 | CB-362-D10 |
| G1 | g-f17fb5 | a link put on a word inside a code block (code block cases) | `not seen` | 35 | CB-027-D27 |
| G1 | g-d62933 | italic applied inside a code block (code block cases) | `not seen` | 35 | CB-027-D25 |
| G1 | g-5d4c8b | red text colour applied inside a code block (code block cases) | `not seen` | 35 | CB-027-D29 |
| G1 | g-77548b | strikethrough applied inside a code block (code block cases) | `not seen` | 35 | CB-027-D26 |
| G1 | g-625f2d | bold applied in math (math cases) | `not seen` | 1 | MA-003-D10 |
| G2 | g-115c0b | everything in the gdoc deleted (any case) | `stopped` | 73 | TH-001-D44 |
| G3 | g-c8e155 | a paragraph indented (any case) | `not seen` | 21 | TH-001-D33 |
| G3 | g-885905 | red text colour applied in a list item (any case) | `not seen` | 6 | FT-001-D29 |
| G3 | g-aa9adf | red text colour applied in a heading (heading cases) | `not seen` | 3 | HD-001-D29 |
| G3 | g-fbff93 | red text colour applied in a paragraph (any case) | `not seen` | 3 | PA-001-D29 |
| G3 | g-9d7623 | red text colour applied in a plain paragraph (any case) | `not seen` | 3 | TH-001-D29 |
| G3 | g-0f7248 | red text colour applied (emphasis cases) | `not seen` | 2 | EM-001-D29 |
| G3 | g-87a9a0 | red text colour applied in a link (link cases) | `not seen` | 2 | LK-001-D29 |
| G3 | g-6b225a | red text colour applied in a table cell (table cases) | `not seen` | 2 | TB-558-D29 |
| G3 | g-eab20e | red text colour applied in a task item (task list cases) | `not seen` | 2 | TL-001-D29 |
| G3 | g-68bac7 | red text colour applied in inline code (code span cases) | `not seen` | 2 | CS-001-D29 |
| G3 | g-d69953 | red text colour applied (strikethrough cases) | `not seen` | 1 | ST-001-D29 |
| G3 | g-c5f029 | red text colour applied in a backslash escape (entities and escapes cases) | `not seen` | 1 | EN-002-D29 |
| G3 | g-b47feb | red text colour applied in a block quote (block quote cases) | `not seen` | 1 | BQ-001-D29 |
| G3 | g-b7595f | red text colour applied in a footnote (footnote cases) | `not seen` | 1 | FN-001-D29 |
| G3 | g-850a1f | red text colour applied in a paragraph of mixed characters (text cases) | `not seen` | 1 | TX-001-D29 |
| G3 | g-6de3e0 | red text colour applied in an HTML block (HTML cases) | `not seen` | 1 | HT-001-D29 |
| G3 | g-3cfa96 | red text colour applied in an alert (alert cases) | `not seen` | 1 | AL-001-D29 |
| G3 | g-765c06 | red text colour applied in an entity (entities and escapes cases) | `not seen` | 1 | EN-001-D29 |
| G3 | g-a41221 | red text colour applied in front matter (front matter cases) | `not seen` | 1 | FM-001-D29 |
| G3 | g-295cde | red text colour applied in inline HTML (HTML cases) | `not seen` | 1 | HT-002-D29 |
| G3 | g-5c1d0d | red text colour applied in math (math cases) | `not seen` | 1 | MA-001-D29 |
| G4 | g-21d086 | a paragraph joined to the next (code block, footer, list, table, task list cases) | `not seen` | 43 | CB-016-D20 |
| G4 | g-bef139 | a line joined to the next in a list item (list cases) | `not seen` | 1 | LI-514-D07 |
| G4 | g-f618ff | a line joined to the next in a paragraph (footer cases) | `not seen` | 1 | FT-563-D07 |
| G6 | g-2629cc | a footnote made at the end of a paragraph (any case) | `conflict` | 21 | TH-001-D41 |
| G7 | g-dbdce2 | a line deleted in an HTML block (HTML cases) | `conflict` | 2 | HT-001-D05 |
| G7 | g-92e326 | a line added by Enter after a line in a paragraph (HTML cases) | `conflict` | 1 | HT-530-D03 |
| G7 | g-53888d | a line added by Enter after a line in an HTML block (HTML cases) | `conflict` | 1 | HT-001-D03 |
| G7 | g-dc89f7 | a line added by Enter after a line in front matter (front matter cases) | `conflict` | 1 | FM-001-D03 |
| G7 | g-605216 | a line added by Enter after a line in inline HTML (HTML cases) | `conflict` | 1 | HT-005-D03 |
| G7 | g-7081c6 | a line added by Enter after the last line in an HTML block (HTML cases) | `conflict` | 1 | HT-001-D16 |
| G7 | g-7b3200 | a line added by Enter after the last line in front matter (front matter cases) | `conflict` | 1 | FM-001-D16 |
| G7 | g-62ccba | a line deleted in HTML (HTML cases) | `conflict` | 1 | HT-557-D05 |
| G7 | g-dd558c | a line deleted in a paragraph (HTML cases) | `conflict` | 1 | HT-530-D05 |
| G7 | g-dd5ea9 | a line deleted in front matter (front matter cases) | `conflict` | 1 | FM-001-D05 |
| G7 | g-034ab2 | a line deleted in inline HTML (HTML cases) | `conflict` | 1 | HT-005-D05 |
| G7 | g-36d551 | a word changed in an HTML block (HTML cases) | `conflict` | 1 | HT-006-D01 |
| G7 | g-c901dd | a word changed in front matter (front matter cases) | `conflict` | 1 | FM-001-D01 |
| G7 | g-0f8275 | text typed in the middle of a line in front matter (front matter cases) | `conflict` | 1 | FM-001-D17 |
| G7 | g-7ba2c5 | a paragraph joined to the next (HTML cases) | `conflict` | 2 | HT-003-D20 |
| G7 | g-6759ab | a line joined to the next in an HTML block (HTML cases) | `conflict` | 1 | HT-001-D07 |
| G7 | g-e928e9 | a line joined to the next in front matter (front matter cases) | `conflict` | 1 | FM-001-D07 |
| G7 | g-75f63d | a line split in two by Enter in an HTML block (HTML cases) | `conflict` | 1 | HT-001-D06 |
| G7 | g-7ff261 | a line split in two by Enter in front matter (front matter cases) | `conflict` | 1 | FM-001-D06 |
| G7 | g-8d99e3 | a line split in two by Shift+Enter in an HTML block (HTML cases) | `conflict` | 1 | HT-001-D12 |
| G7 | g-0e3def | bold applied in an HTML block (HTML cases) | `conflict` | 2 | HT-001-D10 |
| G7 | g-2025b8 | a link put on a word in an HTML block (HTML cases) | `conflict` | 1 | HT-001-D27 |
| G7 | g-d6a8c7 | a link put on a word in front matter (front matter cases) | `conflict` | 1 | FM-001-D27 |
| G7 | g-04efc2 | bold applied in a paragraph (HTML cases) | `conflict` | 1 | HT-530-D10 |
| G7 | g-0ada3e | italic applied in an HTML block (HTML cases) | `conflict` | 1 | HT-001-D25 |
| G7 | g-92f4e7 | italic applied in front matter (front matter cases) | `conflict` | 1 | FM-001-D25 |
| G7 | g-e99ffc | strikethrough applied in an HTML block (HTML cases) | `conflict` | 1 | HT-001-D26 |
| G7 | g-af7983 | strikethrough applied in front matter (front matter cases) | `conflict` | 1 | FM-001-D26 |
| G7 | g-9ab37e | the font Roboto Mono put on a word in an HTML block (HTML cases) | `conflict` | 1 | HT-001-D28 |
| G7 | g-cfab45 | the font Roboto Mono put on a word in inline HTML (HTML cases) | `conflict` | 1 | HT-002-D28 |
| G9 | g-7ae1de | a line added by Enter after a line in a table cell (table cases) | `conflict` | 1 | TB-004-D03 |
| G9 | g-b1295a | a line added by Enter after a line inside a code block (code block cases) | `conflict` | 1 | CB-505-D03 |
| G9 | g-64c09a | a line deleted in a footnote (footnote cases) | `conflict` | 1 | FN-002-D05 |
| G9 | g-eadb5d | a line deleted inside a code block (code block cases) | `conflict` | 1 | CB-505-D05 |
| G9 | g-046d85 | a word changed inside a code block (code block cases) | `conflict` | 1 | CB-505-D01 |
| G9 | g-2b90eb | bold applied inside a code block (code block cases) | `conflict` | 1 | CB-505-D10 |
| G10 | g-7ee246 | a line added by Enter after a line inside a code block (code block cases) | `md unexpected` | 2 | CB-316-D03 |
| G10 | g-4aee4f | a word changed inside a code block (code block cases) | `md unexpected` | 2 | CB-316-D01 |
| G10 | g-43d8e2 | a line added by Enter after a line in a paragraph of mixed characters (line endings cases) | `md unexpected` | 1 | LE-536-D03 |
| G10 | g-3f6719 | a line deleted in a paragraph of mixed characters (line endings cases) | `md unexpected` | 1 | LE-536-D05 |
| G10 | g-e0ed45 | a word changed in a paragraph of mixed characters (line endings cases) | `md unexpected` | 1 | LE-536-D01 |
| G10 | g-4e184d | bold applied in a paragraph of mixed characters (line endings cases) | `md unexpected` | 1 | LE-536-D10 |
| G12 | g-0e094c | a page break inserted at the end (any case) | `md not changed` | 21 | TH-001-D42 |
| G12 | g-2aef1c | a section break inserted at the end (any case) | `md not changed` | 21 | TH-001-D43 |
| G13 | g-a1f01e | a line split in two by Enter in a table cell (table cases) | `md not changed` | 2 | TB-558-D06 |
| G13 | g-bb10ac | a line split in two by Shift+Enter in a table cell (table cases) | `md not changed` | 2 | TB-558-D12 |
| G13 | g-6977a5 | a paragraph joined to the next (alert, block quote cases) | `md not changed` | 2 | AL-001-D20 |
| G11 | g-daac80 | a line added by Enter after a line in a backslash escape (entities and escapes cases) | `md unexpected` | 1 | EN-004-D03 |

This page was generated by [tests/roundtrip/misses.py](roundtrip/misses.py), see that for more.
