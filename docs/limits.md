# What works and what is refused

For each kind of md edit that md2gdoc refuses today, this page lists the edits refused and the similar edits it
writes, so that what to fix can be chosen. It does not list every edit that works. It holds for an md synced
md2gdoc 0.2.0's way, which `init` makes now; an md last synced by md2gdoc 0.1.0 and not yet upgraded to 0.2.0's way
is refused, while `avoid_whole_replace` is true, until `md2gdoc sync --replace FILE` upgrades it, and is otherwise
written by the whole replace instead ([features.md](features.md), "Which push writes what"). It covers edits made
in the md and written to the gdoc only; an edit made in the gdoc and pulled into the md is not on it.

- _Works_: the sync writes the change to the gdoc without writing the whole gdoc again, whether it changes the one
  line or writes that list, table or run of paragraphs again.
- _Works, looks different_: written, but the gdoc then shows it otherwise than Google's import of the md would.
- _Refused_: the sync writes nothing, and one way out is `md2gdoc sync --replace FILE`, which writes the whole gdoc
  again, as a sync does itself where `avoid_whole_replace` is false: its version history no longer shows what
  changed, formatting set in the gdoc is lost, each comment is written again as a new one, and every heading gets a
  new link ([README](../README.md#usage)). The other way out is
  to undo the edit, or to make it in smaller steps where a similar edit works. Under each item, md2gdoc's own cause,
  with what it quotes of the md as `...`, and where the cause is a request not yet seen working there, that
  request's name.
- _Not tested_: the model of a gdoc cannot build that md, so the edit was not run.

Every line is what md2gdoc does on the model of a gdoc, offline ([tests/test_docmodel.py](../tests/test_docmodel.py)),
not confirmed on Google. Each edit was made alone on a short md: a heading, a paragraph, the lines the topic names,
and two paragraphs after them. This page is written by [tests/roundtrip/limits.py](../tests/roundtrip/limits.py), run
from the repository's root with `--write`, which stops when one item's edits fall into two classes: the item is then
reworded or split. After a change to md2gdoc, write it again, since [tests/test_limits.py](../tests/test_limits.py)
fails until then.

## Task lists

A task list is a list of `- [ ]` lines, its marks `[ ]` open, `[x]` completed, `[-]` resolved, `[?]` waiting and `[/]`
in progress. In these lists every `[x]` line stands over a box the gdoc shows done, as Google's import makes it;
md2gdoc's messages call that a ticked box. Each change was made on a list of seven tasks that holds three `[x]`
completed tasks and on the same list with none.

**Works**

- A task reworded, whatever its mark.
- A `[-]` resolved task made `[ ]` open.
- A `[?]` waiting task made `[/]` in progress, or the other way.
- A `[x]` completed task made `[ ]` open, first, last or between two others (its bullet gets an underline setting and
  its paragraph a list-spacing setting of their own, which do not show).
- One task added after a `[x]` completed task, or two; one added after a `[-]` resolved task.
- One or two open tasks added after an open task, between two others or at the end of the list.
- A task deleted: the first of the list, the last, or one or two between two others.
- A `[?]` waiting or `[/]` in progress task deleted, first or last in the list.
- An open task moved down one place or three, up two places but not to the top, or to the bottom.
- In a list with no `[x]` completed task: one or two tasks added above the first; a task moved to the top, one or two at
  once, where neither the moved task nor any it passes holds bold words, a code span or a link.
- In a list with no `[x]` completed task, four tasks long, the third holding bold words, a code span or a link: the
  second task moved to the top, past none of them.
- In a list with no `[x]` completed task: a `[?]` waiting or `[/]` in progress task made `[ ]` open, or deleted between
  two others (the list is written again, and each item's bullet gets an underline setting and its paragraph a
  list-spacing setting of their own, which do not show).
- After the list's last task, a `[x]` completed one: two new tasks, a new paragraph, or a new task and a paragraph after
  it.

**Works, looks different**

- A `[ ]` open task made `[x]` completed, or a `[-]` resolved task made `[x]` completed: the gdoc shows an open box with
  the text `[x]` before the task's words, since no request sets a box done.
- A `[ ]` open task made `[-]` resolved: the gdoc shows an open box with the text `[-]` before the task's words.
- A `[x]` completed task made `[-]` resolved, first, last or between two others: the gdoc shows an open box with the
  text `[-]` before the task's words.
- A `[x]` completed task added after an open task: the gdoc shows an open box with the text `[x]` before the task's
  words.
- A `[x]` completed task moved up or down inside the list, not to the top: the gdoc shows the moved task as an open box
  with the text `[x]` before its words.

**Refused**

- In a list that holds a `[x]` completed task: one or two tasks added above the first; a task moved to the top, one or
  two at once.
  - md2gdoc says: "a ticked box, which one batch cannot write again"
- In a list that holds a `[x]` completed task: a `[?]` waiting or `[/]` in progress task made `[ ]` open, or deleted
  between two others.
  - md2gdoc says: "a ticked box, which one batch cannot write again"
- In a list with no `[x]` completed task, four tasks long, the third holding bold words, a code span or a link: the
  fourth task moved to the top, past it, or the third itself moved to the top.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `deleteContentRange`)
- A `[ ]` open or `[-]` resolved task made `[?]` waiting or `[/]` in progress.
  - md2gdoc says: "a ticked box, which one batch cannot write again"
  - md2gdoc says: "two lists side by side, which Google may join"
- A `[?]` waiting or `[/]` in progress task made `[x]` completed or `[-]` resolved.
  - md2gdoc says: "a ticked box, which one batch cannot write again"
- A `[x]` completed task made `[?]` waiting or `[/]` in progress, anywhere in the list.
  - md2gdoc says: "two lists side by side, which Google may join"
  - md2gdoc says: "a ticked box, which one batch cannot write again"
- A `[?]` waiting or `[/]` in progress task added between two others, or a task added right after one.
  - md2gdoc says: "a ticked box, which one batch cannot write again"
  - md2gdoc says: "two lists side by side, which Google may join"
- The first task put under a heading that has no list.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `createParagraphBullets`)
- The paragraph between two task lists deleted, so that the lists meet.
  - md2gdoc says: "deleting it whole would leave an empty paragraph Google's import of the md does not hold"
- After the list's last task, a `[x]` completed one: a new task and a heading after it, a heading and a task under it,
  or a task, a paragraph and a task.
  - md2gdoc says: "a ticked box, which one batch cannot write again"

## Lists with sub-bullets

A _sub-bullet_ is a list item indented under another item; a _top bullet_ is an item that is not indented. Each change
was made on a list of three top bullets, the first two with sub-bullets and the last with none, as a `-` list, a `*`
list and a numbered list with `-` sub-bullets.

**Works**

- A top bullet or a sub-bullet reworded; bold added in a sub-bullet.
- A top bullet added at the end of the list, where the last top bullet has no sub-bullets.
- The last top bullet deleted, where it has no sub-bullets.

**Refused**

- A sub-bullet added after another or between two, or before a bullet's first sub-bullet.
  - md2gdoc says: "a nested list, which no request is proven to write yet"
- The first sub-bullet added under a top bullet that had none.
  - md2gdoc says: "a nested list, which no request is proven to write yet"
- A sub-bullet deleted, one of two or the only one.
  - md2gdoc says: "a nested list, which no request is proven to write yet"
- A top bullet added at the start of the list or in the middle.
  - md2gdoc says: "a nested list, which no request is proven to write yet"
- A top bullet added at the end of the list, where the last top bullet has a sub-bullet.
  - md2gdoc says: "a nested list, which no request is proven to write yet"
- A top bullet deleted together with its sub-bullets.
  - md2gdoc says: "a nested list, which no request is proven to write yet"
- Two sub-bullets swapped.
  - md2gdoc says: "a nested list, which no request is proven to write yet"
- A sub-bullet made a top bullet, or a top bullet made a sub-bullet.
  - md2gdoc says: "a nested list, which no request is proven to write yet"
- A third level added under a sub-bullet.
  - md2gdoc says: "a nested list, which no request is proven to write yet"

## Lists

Lists with no sub-bullets and no task marks.

**Works**

- An item reworded, or added in the middle or at the end, in a `-`, `*`, `+` or numbered list; an item deleted, the
  first or another, in a `-`, `*` or `+` list.
- In a numbered list: an item deleted, the first or another (the list is written again, and each item's bullet gets an
  underline setting and its paragraph a list-spacing setting of their own, which do not show).
- In a `-`, `*` or numbered list: two items swapped; in a `-` or `*` list: an item added at the start.
- A new `-` or numbered list put between two paragraphs, of one item or more; a list deleted.
- A new paragraph put right after a heading.
- A paragraph made a list item.
- A list item in the middle made a paragraph.
- The first item alone of a `-` list made a `*` item (its bullet gets an underline setting and its paragraph a
  list-spacing setting of their own, which do not show).
- Every item of a `-` or `*` list of three made a numbered item (the list is written again, and each item's bullet gets
  an underline setting and its paragraph a list-spacing setting of their own, which do not show).
- In a list with a blank line between its items: an item reworded.
- In a numbered list that starts past 1: an item reworded, or added in the middle.
- Where a `-` list and a `*` list stand one after the other with only a blank line between: an item reworded or added at
  the end of the second, or added at the start of the first.
- A new paragraph put right after a list; a new heading put right after a paragraph.

**Works, looks different**

- Every item of a numbered list of two made a `-` item: the list is written again, and the gdoc shows its bullets as
  arrows, not dashes.

**Refused**

- In a numbered list: an item added at the start.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `insertText`)
- In a `+` list: an item added at the start, or two items swapped.
  - md2gdoc says: "a list of `...` items, whose bullet no preset is measured to give"
- A new `*` list put between two paragraphs.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `createParagraphBullets`)
- A new `+` list put between two paragraphs.
  - md2gdoc says: "a list of `...` items, whose bullet no preset is measured to give"
- A new `-` or numbered list put right after a heading.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `insertText`)
- A new `-` or numbered list put after a paragraph, right before a heading.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `createParagraphBullets`)
- Every item of a numbered list of three or more made a `-` item.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `insertText`)
- Every item of a `-` list made a `*` item.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `createParagraphBullets`)
- A list item in the middle made a heading.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `updateParagraphStyle`)
- An empty item added to a list.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `insertText`)
- In a list with a blank line between its items: an item added, at the end or in the middle.
  - md2gdoc says: "a blank line between two items, which no request is proven to write"
- A blank line put between two items of a list.
  - md2gdoc says: "a blank line between two items, which no request is proven to write"
- In a numbered list that starts past 1: an item added at the start.
  - md2gdoc says: "a numbered list that does not start at 1, which no request sets"
- A numbered list made to start past 1.
  - md2gdoc says: "a numbered list that does not start at 1, which no request sets"
- Where a `-` list and a `*` or numbered list stand one after the other with only a blank line between: an item added at
  the start of the second.
  - md2gdoc says: "two lists side by side, which Google may join"
- The last item alone of a `-` list made a `*` item.
  - md2gdoc says: "two lists side by side, which Google may join"
- A new heading put right after a list, a task list too, with or without a paragraph after it.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `updateParagraphStyle`)

## Tables

Each change was made on a table of a header and three rows, or where said on none.

**Works**

- A cell's words changed; the header's words changed.
- A row added at the end, in the middle or right under the header; a row deleted, first, middle or last; two rows
  swapped.
- A row added together with a cell or the header changed.
- A column made `:--` (left-aligned) or back, alone or with a row added, in a table of one row or three.
- In a table with a centred column: a cell's words changed, or a row added.
- A table deleted whole between two paragraphs.
- A new table put between two paragraphs, with or without `:--` (left) alignment, a short row or a long one.

**Refused**

- A row added under the header of a table that has a header and no other row.
  - md2gdoc says: "no row of it but the header stands before and after the change, and no request is measured there"
- A column made `:-:` (centred) or `--:` (right-aligned), or back, alone, in a table of one row or three.
  - md2gdoc says: "a table's alignment changed with the number of rows or their order" (md2gdoc's words; no row changed)
- A column made `:-:` (centred) or `--:` (right-aligned) together with a row added or a cell changed.
  - md2gdoc says: "a table's alignment changed with the number of rows or their order"
- A column added.
  - md2gdoc says: "a column added or deleted"
- A cell's words changed to start with a non-breaking space.
  - md2gdoc says: "white space at a cell's edge, or an image, in a row it would write again"
- A table deleted together with the paragraph before it.
  - md2gdoc says: "a table deleted with what stands beside it, which no request is measured doing but for a whole gdoc"
- A table deleted that stands right before a code block.
  - md2gdoc says: "a table deleted before what is no paragraph, which no request is measured doing"
- A new table put right after a heading.
  - md2gdoc says: "a new table that does not stand between two plain paragraphs, where no request is measured making
    one"
- A new table put right after another table, with a paragraph after it.
  - md2gdoc says: "a table's header or rows of more than one table changed with the number of rows"
- A new table with a column centred or right-aligned.
  - md2gdoc says: "a new table with a column's alignment, which no request is proven to set"
- A new table whose cell starts with a non-breaking space.
  - md2gdoc says: "an image in a new table, or white space at a cell's edge, which no request is proven to write"
- A new table put in together with a new paragraph after it.
  - md2gdoc says: "it holds a table, which no request is proven to make yet"
- A paragraph made a table, or a table made a paragraph.
  - md2gdoc says: "it holds a table, which no request is proven to make yet"
  - md2gdoc says: "it holds a table, which no request is proven to rewrite yet"

## Code blocks

Each change was made on a fenced code block of two lines between two paragraphs, or where said on none.

**Works**

- A code line changed, added or deleted.
- A code block deleted, or moved down past a paragraph.
- A paragraph next to a code block changed, added or deleted.
- A code block's language changed to another name Google gives the same, as `sh` to `bash` or `js` to `javascript`:
  nothing needs writing.
- Where a heading follows a code block, with or without a blank line between: a code line changed, or the heading
  reworded.
- Where a paragraph follows a code block: the code block deleted, or the paragraph deleted.

**Works, looks different**

- A new code block put right after a plain paragraph, its lines only letters, digits, spaces and
  `` ` = _ - > # * + . [ ] ``: it is written in its literal form, the fences and the code as plain text joined to the
  paragraph before it, with no code block.

**Refused**

- A new code block put right after a plain paragraph, its lines holding other characters, as `(`.
  - md2gdoc says: "a new code block, which no request makes: Google drops the code mark U+E907 an insert carries, so the
    block would be lost"
- A new code block put right after a heading or a list.
  - md2gdoc says: "a new code block, which no request makes: Google drops the code mark U+E907 an insert carries, so the
    block would be lost"
- A code block's language changed, added or removed, its lines left as they were.
  - md2gdoc says: "a code block's language changed, which no request sets"
- A code block's language changed together with a line of it.
  - md2gdoc says: "a new code block, which no request makes: Google drops the code mark U+E907 an insert carries, so the
    block would be lost"
- A code block's opening fence deleted, so that its lines become a paragraph.
  - md2gdoc says: "a new code block, which no request makes: Google drops the code mark U+E907 an insert carries, so the
    block would be lost"
- A code block's closing fence deleted, so that the rest of the md becomes code.
  - md2gdoc says: "deleting it whole would leave an empty paragraph Google's import of the md does not hold"
- A tab put in a code line.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `insertText`)
- Where a heading follows a code block, with or without a blank line between: the heading's level changed.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `deleteContentRange`)
- Where a heading follows a code block, with or without a blank line between: the heading deleted.
  - md2gdoc says: "deleting it whole would leave an empty paragraph Google's import of the md does not hold"
- Where a heading follows a code block, with or without a blank line between: the code block deleted.
  - md2gdoc says: "its code block's closing mark shares a paragraph with the heading after it"
- Where a heading follows a code block, with or without a blank line between: the code block and the heading deleted.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `updateParagraphStyle`)
- Where a heading follows a code block, with or without a blank line between: a paragraph put between them.
  - md2gdoc says: "the code block before it shares its closing mark's paragraph with a heading"

## Quotes and horizontal rules

**Works**

- A quote reworded or deleted; a paragraph next to it changed, added or deleted.
- A horizontal rule deleted, or written `***` in place of `---`; a paragraph next to one changed.

**Works, looks different**

- A new quote put right after a plain paragraph: it is written in its literal form, `> A quote.` as plain text joined to
  the paragraph before it.
- A new `---` horizontal rule put right after a plain paragraph: it is written in its literal form, `---` as plain text
  joined to the paragraph before it.

**Refused**

- A new quote put right after a heading.
  - md2gdoc says: "it holds a quote or a block inside a list item, whose indent no request is proven to set"
- A second paragraph added inside a quote.
  - md2gdoc says: "it holds a quote or a block inside a list item, whose indent no request is proven to set"
- A paragraph made a quote, or a quote made a paragraph.
  - md2gdoc says: "it holds a quote or a block inside a list item, whose indent no request is proven to set"
  - md2gdoc says: "it holds a quote, whose indent no request is proven to set"
- A new `***` or `___` horizontal rule put right after a plain paragraph.
  - md2gdoc says: "it holds a rule, which no request makes"
- A new horizontal rule put right after a heading.
  - md2gdoc says: "it holds a rule, which no request makes"

## Paragraphs and headings

**Works**

- A paragraph reworded, added, deleted, joined to the one before it, split in two, or moved.
- Bold, italic, strikethrough or a code span added to a word.
- A heading reworded, its level changed, added, deleted, or made a paragraph; a paragraph made a heading.
- A new paragraph or list put last in the md.
- A line break inside a paragraph, made by two spaces or a `\` at the end of a line.
- A non-breaking space put between two words of a paragraph; a new paragraph holding a tab.

**Refused**

- A new heading put first in the md, above the one that was first.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `updateParagraphStyle`)
- A heading emptied, or a new heading with no words.
  - md2gdoc says: "it would hold a unit with no words, or a line of none at its edge, which the gdoc would not show"
- A line break inside a paragraph made by `<br>`.
  - md2gdoc says: "a hard break in a unit"
- A paragraph whose words start or end with a non-breaking space.
  - md2gdoc says: "white space at a unit's start or end, which no request is proven to write"
- A tab put between two words of a paragraph the gdoc already holds.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `insertText`)
- A code span that starts or ends with a backtick character added to a paragraph.
  - md2gdoc says: "md2gdoc cannot rewrite a block that holds a code span that opens or ends with a backtick, which
    Google's export writes with no space inside its fence (CS-002 raw), so that the gdoc after any write would not read
    as the md"

## Links

Each link was put on a word of a paragraph.

**Works**

- A link added to `https://` or `http://`, to an `#anchor`, to a relative path as `docs/a.md`, or to `mailto:`; an
  address in `<` `>`; a link's title.
- A link added whose host name has a port, is a number, or has a letter outside ASCII.
- A link's address changed.

**Refused**

- A link put on a heading's words.
  - md2gdoc says: "its rewrite needs a request md2gdoc has not yet seen Google apply in that place"
    (request: `updateTextStyle`)
- A link added to another scheme, as `ftp:` or `tel:`.
  - md2gdoc says: "a link to `...`, a kind of target no request was measured writing"
- A link added with an empty address, `//host`, `?q` alone or an IPv6 host.
  - md2gdoc says: "a link to `...`, a kind of target no request was measured writing"
- A link added whose host name holds an `_`.
  - md2gdoc says: "a link to `...`, a kind of target no request was measured writing"

## HTML

**Works**

- Inline HTML, as `<b>`, or an HTML comment inside a line.

**Refused**

- An HTML comment or an HTML block added on lines of its own.
  - md2gdoc says: "it holds an HTML block, which no request makes"

**Not tested**

- Any change in an md that holds an HTML comment or an HTML block on lines of its own.
  - The model of a gdoc does not build an md that holds an HTML comment.
  - The model of a gdoc does not build an md that holds HTML.

## Images

**Refused**

- An image added.
  - md2gdoc says: "it holds an image"

**Not tested**

- Any change in an md that holds an image.
  - The model of a gdoc does not build an md that holds an image.

## Front matter

Front matter is the block between two `---` lines at the very top of an md.

**Works**

- A paragraph changed in an md that has front matter.

**Refused**

- Front matter added or changed.
  - md2gdoc says: "it holds front matter, which no request makes"
- Front matter deleted.
  - md2gdoc says: "the gdoc does not hold its units as the md does, one for one and in order"

## Formatting a person set in the gdoc

Two kinds were tested, each set on the model of a gdoc as a person sets it in the Docs editor: one word highlighted, and
one font (Georgia) set on all the gdoc's text.

**Works**

- A word changed in a paragraph that holds a highlighted word, or the highlighted word deleted.
- An item added at the start of a list that holds a highlighted word.
- In a gdoc whose text is all in one font: a paragraph reworded.

**Refused**

- A highlighted word moved inside its paragraph, or its paragraph joined to the one before.
  - md2gdoc says: "the write would lose formatting set in the gdoc, which no request is proven to put back there ('...':
    a highlight)"
- Two items swapped in a list, one of them holding a highlighted word.
  - md2gdoc says: "the write would lose formatting set in the gdoc, which no request is proven to put back there ('...':
    a highlight)"
- In a gdoc whose text is all in one font: a heading's first word changed, or its level.
  - md2gdoc says: "the write would lose formatting set in the gdoc, which no request is proven to put back there ('...':
    a font)"

## Control characters

An md that holds U+0000 or any other character below U+0020 but a tab, LF and CR, a vertical tab or a form feed
among them, is refused whole before any call to Google, whatever the edit: `init`, `push`, `sync` and
`md2gdoc auto FILE --run` write nothing on either side, since Google's import drops such a character or makes a
vertical tab a line break. `pull` and `status` are not refused, and `status` says the next sync would be. This holds
for an md last synced by md2gdoc 0.1.0 too. md2gdoc writes none into an md itself: where Google's export of the gdoc
holds a vertical tab, as it gives a line break typed in a code block or a table cell, it becomes a line break in code
and a space elsewhere, so only a character a person typed into the md is refused. A line break typed in a gdoc's
table cell becomes a space at any whole replace of the gdoc, the upgrade included, since an md cannot hold a line
break inside a table cell.

- md2gdoc says: "sync refused: notes.md holds a control character on lines 12, 30 and 41, the first U+000B; Google's
  import drops such a character or makes it a line break, so nothing was sent and nothing written"

It names up to five lines of each md. It then prints a command that makes a vertical tab or a form feed a space and
removes every other such character, a tab, LF and CR kept, and changes the md in place. On macOS and Linux it is
this, with the md's path:

```sh
perl -pi -e 'tr/\x0b\x0c/  /; tr/\x00-\x08\x0e-\x1f//d' notes.md
```

On Windows, which may have no perl, it prints a line for cmd that runs the Python md2gdoc runs on and does the same;
in PowerShell, where that Python's path stands in double quotes, put `& ` before the line. Where a vertical tab stood
for a line break, as in a code block, put the line break there instead.

## Not covered

No line above answers for these, since the model of a gdoc does not build them or no edit here reached them:

- A later edit to a block written in its literal form: a code block, quote or horizontal rule put right after a
  paragraph, which the gdoc holds as plain text, and any edit to it or beside it afterwards.
- Footnotes: the model writes a footnote as plain text, so no line here can be trusted for an md that holds one.
- Paragraph formatting set in the gdoc, such as a centred title or a changed line spacing.
- An edit at the md's end while the gdoc holds the footer, and words typed in the gdoc after the footer.
- Words typed after the footer's label on its own line, on either side, are dropped when the footer is next written,
  since the footer is md2gdoc's own, read-only, as release 0.2.0 drops them; so are words typed after the footer's
  link, the gdoc's last line, where a click at the gdoc's end puts the cursor.
- Backspace at the start of the footer's label in a gdoc joins the label onto the last line of the body: nothing is
  lost, but every later sync says "the gdoc's footer is left as it is" until the label stands on a line of its own
  again (press Enter before it) or `md2gdoc sync --replace FILE` runs.
- A line typed in the gdoc between the footer's label and its first item: the content stays whole and one footer on
  each side, but each paragraph added at the md's end then lands in the gdoc under the label, after that line, until
  someone moves the typed line above the label or runs `md2gdoc sync --replace FILE`.
- The footer's label in a gdoc whose body ends in a code block: it stays the old paragraph `Read-only Footer For Sync`,
  since a heading right under the block would make a later delete of the block refused, and becomes the heading
  `## Read-only Footer - DO NOT EDIT BELOW` at a write after the body ends in another block. A gdoc whose label a
  person gave another level keeps that level.
- An image the gdoc holds already, which no md here held. On Google, an image that is the md's last block, right
  above the footer, makes every edit of the md refused, exit 3, "the Doc's paragraphs do not read as its export's
  units" (the live run's stage 9, N2's image, both runs; the same under the old label before PT-059).
- Formatting set in the gdoc on a table's row, when the row is deleted, moved or given another row's words.
- In a gdoc whose text is all in one font, a heading's last word changed or a new heading added: written, but whether
  it then reads back bold is not known, since the model and Google may differ on what style an inserted word takes.
- An edit made in the gdoc and pulled into the md.
