# Test examples

One case per markdown feature, for Chad to mark: where does content end and formatting begin? Read it beside its Doc.

- A case is a heading with an id (`TE-01` and up), the question it settles, a small example and a mark line.
    - Where the Doc could show a feature in more than one way, each candidate is a sub-case (`TE-09a`, `TE-09b`).
    - A sub-case has its own mark line and says what that candidate gives up. Several of one case may be approved.
- To mark a case, write one word after the colon of its mark line: `approved`, `fail` or `maybe`.
    - `approved`: keep it this way. `fail`: it must not stay this way. `maybe`: not decided yet.
    - A note may follow the word on the same line, as in `Mark TE-09a: maybe - the title matters in two of my files`.
    - Write the mark in the Doc or in the file, whichever is at hand; a sync carries it to the other side.
    - Judge both directions: how the example looks in the Doc, and what the file holds after a sync.
- The *Doc's form* is the Doc's text as the tool reads it back; *comes back* in a case means that form.
    - The file takes the Doc's form only for a line changed in the Doc; a mark alone leaves the example as written.
- To see it, change a word of the example's line in the Doc and sync.
    - Or run `pull --force --dry-run` on the file: it prints every difference between the two and writes nothing.
- *Today* is what the tool does now. The *literal form* is the markdown source shown in the Doc as plain text.
- A case that says *In the Doc* asks for an edit made in the Doc before it is marked.
- An id is never renumbered, and a new case takes the next free number.
- Every push of this file is a whole replace today, since it holds what the edit path cannot write (TE-18, TE-25).

## TE-01 Headings, levels 4 to 6

Question: do the three lower heading levels look right in the Doc? Levels 1 to 3 are this file's own headings.

#### Heading four

##### Heading five

###### Heading six

Mark TE-01: approved - Heading five and six are smaller than normal font size.

## TE-02 Setext headings

Question: an underlined heading, once changed in the Doc, comes back as `#` or `##`, same text and level. Fine?

Setext level one
================

Setext level two
----------------

Mark TE-02: maybe - not sure i understand the ask - i do see double underline as H1 in google doc, single underline as H2.

## TE-03 Bold, italic and both

Question: do the three emphasis styles, and one nested in another, look right and come back as written?

Plain, **bold**, *italic*, ***both*** and **bold with *italic* inside**.

Mark TE-03: approved

## TE-04 Emphasis written with underscores

Question: once the line is changed in the Doc, `_italic_` and `__strong__` come back as `*italic*` and `**strong**`. Ok?

Here is _underscore italic_ and __underscore strong__ in a line.

Mark TE-04: maybe, not sure i understand ask.

## TE-05 Strikethrough

Question: does struck text look right and come back as written?

Some ~~struck~~ text in a line.

Mark TE-05:

## TE-06 Code spans

Question: do code spans keep every character, with a backtick, stars and a tag inside?

Spans: `code`, ``a `b` c``, `a*b*c`, `<tag>` and `**not bold**`.

Mark TE-06:

## TE-07 Trailing spaces inside a code span

Question: the span below ends with two spaces, which the export moves outside the span. Content or formatting?

A span with two spaces at its end: `code  ` and the text after it.

Mark TE-07:

## TE-08 Link

Question: does a link keep its text and its address?

A [link](https://example.com/page) in a line.

Mark TE-08:

## TE-09 Link title

Question: is a link's title content? Written as `[titled link](https://example.com/c "The title")`.

The literal form as plain text is written with entities, `&#91;` for `[`: a written `\[` is dropped before the push.

### TE-09a Link title: a link without its title (today)

Gives up: the title, which is not in the Doc and is dropped from the file's line once that line comes back.

A [titled link](https://example.com/c "The title") in a line.

Mark TE-09a:

### TE-09b Link title: the literal form in a code span

Gives up: the link itself, which is no longer one in the Doc; the whole source shows in monospace.

A `[titled link](https://example.com/c "The title")` in a line.

Mark TE-09b:

### TE-09c Link title: the literal form as plain text

Gives up: the link in the Doc; and once the line is changed there it comes back as the link itself, title and all.

Not measured: what Google's import shows for the entities; the tool sends them as written.

A &#91;titled link&#93;(https://example.com/c "The title") in a line.

Mark TE-09c:

## TE-10 Reference links and their definitions

Question: are a reference link's label and its definition line content, or is the link all that matters?

The literal form as plain text is written with entities, `&#91;` for `[`: a written `\[` is dropped before the push.

### TE-10a Reference links: inline links (today)

Gives up: the labels and definitions, not in the Doc; a line changed there comes back inline, its definition left.

A [full reference][te10], a [collapsed one][] and a [shortcut].

[te10]: https://example.com/full

[collapsed one]: https://example.com/collapsed

[shortcut]: https://example.com/shortcut

Mark TE-10a:

### TE-10b Reference links: the literal form in code spans

Gives up: the link, which is no longer one in the Doc; the source shows in monospace, the definition as a line.

A `[full reference][te10b]` in a line.

`[te10b]: https://example.com/full`

Mark TE-10b:

### TE-10c Reference links: the literal form as plain text

Gives up: the link in the Doc; and a line changed there comes back with its brackets, a reference link again.

Not measured: what Google's import shows for the entities; the tool sends them as written.

A &#91;full reference&#93;&#91;te10c&#93; in a line.

&#91;te10c&#93;: https://example.com/full

Mark TE-10c:

## TE-11 Autolinks

Question: once changed in the Doc, `<https://...>` comes back as the bare address and `<mailto:...>` as a link. Fine?

Autolinks <https://example.com/a> and <mailto:someone@example.com> in a line.

Mark TE-11:

## TE-12 Bare addresses

Question: once the line is changed in the Doc, a bare `www.` name and an e-mail address come back as links. Fine?

Bare https://example.com/b and www.example.com and someone@example.com in a line.

Mark TE-12:

## TE-13 Entities

Question: once the line is changed in the Doc, each entity comes back as its character, `&copy;` as the sign. Fine?

Entities: &amp; &lt; &copy; &#169; and a no-break&nbsp;space.

Mark TE-13:

## TE-14 Ampersands

Question: the tool drops the backslash of `R\&D` and keeps that of `\&copy;`, so it stays text. Right on both counts?

The first sync that writes the file rewrites the example in the file itself: its `R\&D` becomes `R&D`.

Plain R&D and AT&T, then R&D with a written escape, then \&copy; which is text and not the sign.

Mark TE-14:

## TE-15 A written escape inside a line

Question: the backslashes below are dropped before the push, so the stars become italics in the Doc. Content lost?

Written as `snake\_case, \*stars\*, a \[bracket\] and 2 \+ 2`.

The first sync that writes the file drops the four kinds of backslash from the example in the file itself.

A line with snake_case, *stars*, a [bracket] and 2 + 2 in it.

Mark TE-15:

## TE-16 A written escape at the start of a line

Question: these five escapes are kept, since without one the line would become a block. Each stays plain text?

\# not a heading

\- not a bullet

1\. not a numbered item

\> not a quote

\--- not a rule

Mark TE-16:

## TE-17 Unicode and a tab

Question: do accents, CJK, an emoji, curly quotes, an en dash and a tab survive both ways?

Unicode: café, 日本語, emoji 🎉, quotes “curly”, an en dash 2–5, and a tab	here.

Mark TE-17:

## TE-18 Two lines of one paragraph

Question: is the line break inside a paragraph content? The edit path does not write a paragraph that holds one.

### TE-18a Two lines: kept as two lines of one paragraph (today)

Gives up: the edit path, since the Doc holds a Shift+Enter break and every push of the file is a whole replace.

The first line of one paragraph
and the second line of the same paragraph.

Mark TE-18a:

### TE-18b Two lines: joined into one line

Gives up: the file's line break, which would come back as a space. Shown here by writing the text as one line.

The first line of one paragraph and the second line of the same paragraph.

Mark TE-18b:

### TE-18c Two lines: a paragraph each

Gives up: the paragraph, which becomes two with a gap between. Shown here by writing two paragraphs.

The first line of one paragraph

and the second line of the same paragraph.

Mark TE-18c:

## TE-19 Hard line break

Question: a line ending in two spaces keeps its break in the Doc, and the file loses the two spaces. Formatting only?

Written as `two spaces` and then two spaces before the line's end.

The first sync that writes the file drops them in the file itself, which leaves the soft break of TE-18a.

A line that ends in two spaces
and the line after the hard break.

Mark TE-19:

## TE-20 Nested bullet list

Question: do three levels of bullets keep their text and their levels?

- Top one
    - Nested two
        - Nested three
- Top two

Mark TE-20:

## TE-21 Bullet markers

Question: do the three bullet markers each come back as written, and look the same in the Doc?

Stars:

* Star one
* Star two

Pluses:

+ Plus one
+ Plus two

Dashes:

- Dash one
- Dash two

Mark TE-21:

## TE-22 Numbered list with a nested step

Question: does a numbered list keep its numbers and its nested step?

1. First
2. Second
    1. Sub-step

Mark TE-22:

## TE-23 Numbering style and a start past 1

Question: do `1)` numbering and a list that starts at 5 come back as written?

1) Paren one
2) Paren two

Starting at five:

5. Five
6. Six

Mark TE-23:

## TE-24 A blank line between two lists

Question: the Doc drops the blank line between these two lists, so its form is one list. Is the blank line content?

The file keeps the blank line until the items on both sides of it are changed in the Doc, or `pull --force` writes it.

- First list, item one
- First list, item two

- Second list, item one
- Second list, item two

Mark TE-24:

## TE-25 A loose list

Question: is the blank line between a list's items content? A loose list makes every push a whole replace.

### TE-25a Loose list: kept loose (today)

Gives up: the edit path, since the Doc holds an empty paragraph between the items.

- Loose item one

- Loose item two

Mark TE-25a:

### TE-25b Loose list: made tight

Gives up: the blank lines between the items. Shown here by writing the list tight.

- Tight item one
- Tight item two

Mark TE-25b:

## TE-26 A list right after a paragraph line

Question: the Doc gets an empty paragraph above this list, a blank line the file does not have. Formatting only?

A paragraph line right above a list:
- item one
- item two

Mark TE-26:

## TE-27 A continuation line under a list item

Question: the first item's second line has no indent; once changed in the Doc, it comes back indented by two. Fine?

- An item that goes on
on a line with no indent
- The next item

Mark TE-27:

## TE-28 Unticked box

Question: does an unticked box show as a checkbox in the Doc and come back as written?

- [ ] An unticked box

Mark TE-28:

## TE-29 Ticked box

Question: how should a box ticked in the file reach the Doc? The edit path cannot set a tick.

### TE-29a Ticked box: a real ticked checkbox (today)

Gives up: the edit path, since a tick made in the file takes a whole replace; a tick made in the Doc does not.

- [x] A ticked box

Mark TE-29a:

### TE-29b Ticked box: the literal form

Gives up: the checkbox, which cannot be clicked in the Doc; the line shows as plain text.

\- [x] A ticked box, in the literal form

Mark TE-29b:

## TE-30 A resolved task line

Question: is the `-` of `- [-]` content? The Doc has only ticked and unticked boxes.

### TE-30a Resolved line: an unticked box (today)

Gives up: the `-`, which the Doc does not show; the file keeps it until that line's text is edited in the Doc.

- [-] A resolved task line

Mark TE-30a:

### TE-30b Resolved line: the literal form

Gives up: the checkbox; the line shows as plain text, `[-]` and all.

\- [-] A resolved task line, in the literal form

Mark TE-30b:

## TE-31 Nested boxes

Question: do boxes under boxes, and a plain bullet under a box, keep their levels and their ticks?

- [ ] Parent box
    - [x] Child box, ticked
        - [ ] Grandchild box
    - A plain bullet under a box

Mark TE-31:

## TE-32 Table

Question: how should a table reach the Doc, given that the edit path writes no change inside a real one?

The choice of TE-34d, one paragraph with line breaks against a paragraph per line, applies here too.

### TE-32a Table: a real table (today)

Gives up: the edit path when a cell changes in the file; a cell edited in the Doc comes back to the file.

| Name | Qty |
| --- | --- |
| Pen | **2** |

Mark TE-32a:

### TE-32b Table: the literal form, a plain paragraph per row

Gives up: the grid; each row is a line of text with its bars, and bold inside a cell still shows as bold.

\| Name \| Qty \|

\| --- \| --- \|

\| Pen \| **2** \|

Mark TE-32b:

### TE-32c Table: the literal form, a monospace paragraph per row

Gives up: the grid, and bold inside a cell, which shows as its stars.

`| Name | Qty |`

`| --- | --- |`

`| Pen | **2** |`

Mark TE-32c:

## TE-33 Table alignment

Question: the colons that align a column are dropped before the push and from the file. Content or formatting?

Written with the row `| :--- | ---: |`, which the first sync that writes the file makes `| --- | --- |` there.

| Left | Right |
| --- | --- |
| a | 1 |

Mark TE-33:

## TE-34 Fenced code block

Question: how should a fenced code block reach the Doc so that an edit made there comes back between its fences?

### TE-34a Code block: a code run (today)

Gives up: the fence lines and the language, which the Doc does not show, and the grey background.

```
def hello():
    return "world"
```

Mark TE-34a:

### TE-34b Code block: the literal form, a plain paragraph per line

Gives up: monospace, and tight lines; the indent is held by no-break spaces.

\`\`\`python

def hello():

&nbsp;&nbsp;&nbsp;&nbsp;return "world"

\`\`\`

Mark TE-34b:

### TE-34c Code block: the literal form, a monospace paragraph per line

Gives up: tight lines; a gap shows between the code lines.

` ```python `

`def hello():`

`    return "world"`

` ``` `

Mark TE-34c:

### TE-34d Code block: the literal form, one paragraph with line breaks

Gives up: monospace, and the edit path, since the lines are held by Shift+Enter breaks.

\`\`\`python
def hello():
&nbsp;&nbsp;&nbsp;&nbsp;return "world"
\`\`\`

Mark TE-34d:

### TE-34e Code block: Google's own import of a fence

Gives up: the fence lines and the language, which do not come back, so the file would lose its block.

Shown by a fence one space in, which the tool makes no code run; it adds two spaces to the end of the first code line.

 ```python
 def hello():
     return "world"
 ```

Mark TE-34e:

### TE-34f Code block: Chad test

Chad notes that triple backticks that do not have space in front are bad, lose code block.
So sync should make sure there's at least one blank space before triple backticks at start of line.
In sublime, 1-3 spaces before backtick preserve formatting, 4 spaces lose it.


 ```python
 def hello():# python one space
     return "world"  # four spaces more from previous line
 ```

  ```python
def hello():# CHANGED python two spaces
    return "world"  # two spaces more from previous line
  ```

   ```python
   def hello():# python three spaces
 return "CHANGED world"  # CHANGED one space more from previous line
   ```

    ```python
    def hello():# python four spaces
       return "world"  # four spaces
    ```

    ```python
    def hello():
       return "world"  # four spaces again
    ```


```python CHANGED 
def hello():  
    &nbsp;&nbsp;&nbsp;&nbsp;return "world" # four &nbsp; spaces
        # four normal spaces
    \`\`\`

CHANGED empty line to text

    \`\`\`python
~~~ CHANGED
    fenced with tildes
    ~~~
## other formatting CHANGED
etc  
    \`\`\`


 ```bash
def hello(): # CHANGED bash one space  
     return "world"
 ```

 ```sql
# CHANGED adding sql:CREATE TABLE employee(
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(30) NOT NULL,
  profile VARCHAR(40) DEFAULT 'engineer'
) ENGINE = InnoDB;
  
     return "world"
 ```

Mark TE-34f:


## TE-35 The language of a fence

Question: is a fence's language content? The Doc cannot hold it; it comes back only from the file's own fence.

```
select 1;
```

Mark TE-35:

## TE-36 Indent, a tab and a blank line inside a fence

Question: do the four-space indent, the tab and the blank line inside this block survive both ways?

```
if ready:
    go()

	tabbed line
```

Mark TE-36:

## TE-37 Tilde fence

Question: does a block fenced with tildes look the same as one fenced with backticks, and come back with tildes?

~~~
fenced with tildes
~~~

Mark TE-37:

## TE-38 Indented code

Question: how should code written with a four-space indent reach the Doc?

### TE-38a Indented code: a paragraph per line (today)

Gives up: the indent: in the Doc's form the two lines are two plain paragraphs and code no more.

    indented code line
    second indented line

Mark TE-38a:

### TE-38b Indented code: a code run, as a fence is

Gives up: the four-space form, which would come back as a fence. Shown here by writing a fence.

```
indented code line
second indented line
```

Mark TE-38b:

## TE-39 Fenced code inside a list item

Question: a fence under a list item is sent as it is and loses its shape. Is this layout worth supporting?

- An item with code:

  ```
  echo hi
  ```
- The next item

Mark TE-39:

## TE-40 An edit made in the Doc inside a code block

Question: does a change made in the Doc to a line of code come back to the file between its fences?

In the Doc: change `1` to `2` in the code below and sync. Approved when the file reads `count = 2` inside the fence.

```
count = 1
```

Mark TE-40:

## TE-41 Blockquote

Question: how should a quote reach the Doc? In the Doc a real quote is an indented paragraph.

### TE-41a Quote: an indented paragraph (today)

Gives up: the edit path when the quote changes in the file; the `>` marks are not in the Doc.

> A quote line
> and its second line

Mark TE-41a:

### TE-41b Quote: the literal form

Gives up: the indent; the line shows as plain text with its `>` mark.

\> A quote line, in the literal form

Mark TE-41b:

## TE-42 A quote inside a quote

Question: the Doc's form has an empty `>` line above the quote's first line and under the nested one. Fine?

The file keeps its own form here even when a quote line is changed in the Doc; `pull --force` would write the two lines.

> Outer quote
>
> > Nested quote

Mark TE-42:

## TE-43 A list inside a quote

Question: does a quoted list keep its items and its quote?

> - Quoted item
> - Another quoted item

Mark TE-43:

## TE-44 Alert

Question: an alert reaches the Doc as a quote whose first line is the marker `[!NOTE]`. Good enough?

> [!NOTE]
> Useful information in a note.

Mark TE-44:

## TE-45 Two alerts back to back

Question: the Doc's form is one quote, an empty `>` line between the two alerts. Content changed?

The file keeps its two quotes even when an alert's line is changed in the Doc; `pull --force` would write the one quote.

> [!WARNING]
> The first alert.

> [!TIP]
> The second alert, right after the first.

Mark TE-45:

## TE-46 Horizontal rule

Question: how should a rule reach the Doc?

### TE-46a Rule: a real rule (today)

Gives up: the edit path when a rule is added or removed in the file.

---

Mark TE-46a:

### TE-46b Rule: the literal form

Gives up: the line across the page; the Doc shows three dashes as text.

\---

Mark TE-46b:

## TE-47 Rule styles

Question: in the Doc's form each of these three rules is `---`. Formatting only?

The file keeps its own three, a rule having no text to change in the Doc; `pull --force` would write `---`.

Stars:

***

Underscores:

___

Spaced dashes:

- - -

Mark TE-47:

## TE-48 An image on a line of its own

Question: is an image's address content? The Doc holds the picture and not where it came from.

The literal form as plain text is written with entities, `&#91;` for `[`: a written `\[` is dropped before the push.

### TE-48a Image: the picture (today)

Gives up: the address: the Doc's form is `![alt][image1]`, with the picture's data in a line at the end.

![md2gdoc test image](https://github.githubassets.com/favicons/favicon.png)

Mark TE-48a:

### TE-48b Image: the literal form in a code span

Gives up: the picture, which the Doc does not show; the source shows in monospace.

`![md2gdoc test image](https://github.githubassets.com/favicons/favicon.png)`

Mark TE-48b:

### TE-48c Image: a link to the picture

Gives up: the picture in the Doc, and the `!` that makes it an image in the file; the address is kept.

[md2gdoc test image](https://github.githubassets.com/favicons/favicon.png)

Mark TE-48c:

### TE-48d Image: the literal form as plain text

Gives up: the picture in the Doc; and once the line is changed there it comes back as the image itself.

Not measured: what Google's import shows for the entities; the tool sends them as written.

!&#91;md2gdoc test image&#93;(https://github.githubassets.com/favicons/favicon.png)

Mark TE-48d:

## TE-49 An image inside a line, with a title

Question: how should an image inside a line reach the Doc? Every push of a file that holds one is a whole replace.

The literal form as plain text is written with entities, `&#91;` for `[`: a written `\[` is dropped before the push.

### TE-49a Image in a line: the picture (today)

Gives up: the address, as TE-48a does, and the edit path for the whole file.

An image ![small icon](https://github.githubassets.com/favicons/favicon.png "Icon title") inside a line.

Mark TE-49a:

### TE-49b Image in a line: the literal form in a code span

Gives up: the picture, which the Doc does not show; the source shows in monospace.

An image `![small icon](https://github.githubassets.com/favicons/favicon.png "Icon title")` inside a line.

Mark TE-49b:

### TE-49c Image in a line: the literal form as plain text

Gives up: the picture in the Doc; and once the line is changed there it comes back as the image itself.

Not measured: what Google's import shows for the entities; the tool sends them as written.

An image !&#91;small icon&#93;(https://github.githubassets.com/favicons/favicon.png "Icon title") inside a line.

Mark TE-49c:

## TE-50 Footnote

Question: how should a footnote reach the Doc? Every push of a file that holds one is a whole replace.

The literal form as plain text is written with entities, `&#91;` for `[`: a written `\[` is dropped before the push.

### TE-50a Footnote: a real footnote (today)

Gives up: the edit path for the whole file. Not measured: whether the label `te50` comes back or a number does.

A claim with a footnote[^te50].

[^te50]: The text of the footnote.

Mark TE-50a:

### TE-50b Footnote: the literal form in code spans

Gives up: the footnote at the foot of the page; the reference and the note show in monospace where they are written.

A claim with a footnote`[^1]`.

`[^1]: The text of the footnote.`

Mark TE-50b:

### TE-50c Footnote: the literal form as plain text

Gives up: the footnote at the foot of the page; and a line changed in the Doc comes back as real footnote markup.

Not measured: what Google's import shows for the entities; the tool sends them as written.

A claim with a footnote&#91;^1&#93;.

&#91;^1&#93;: The text of the footnote.

Mark TE-50c:

## TE-51 Inline HTML: bold and emphasis tags

Question: once the line is changed in the Doc, `<b>` and `<em>` come back as `**` and `*`. Formatting only?

Raw HTML <b>bold</b> and <em>emphasis</em> in a line.

Mark TE-51:

## TE-52 Inline HTML: a break tag

Question: once changed in the Doc, the line comes back as two paragraphs, the `<br>` a paragraph break. Content changed?

A line with a break<br>after it.

Mark TE-52:

## TE-53 Inline HTML: a styled span

Question: the span's text survives; once the line is changed in the Doc, its tag and colour leave the file. Lost?

A <span style="color:red">red span</span> in a line.

Mark TE-53:

## TE-54 Inline HTML: a script tag

Question: is the text inside a `<script>` content?

The literal form as plain text is written with entities, `&lt;` for `<`: a written `\<` is dropped before the push.

### TE-54a Script: dropped (today)

Gives up: the tag and the text inside it, on both sides once the line comes back.

Before <script>alert(10)</script> after.

Mark TE-54a:

### TE-54b Script: the literal form in a code span

Gives up: nothing of the text; the source shows in monospace.

Before `<script>alert(11)</script>` after.

Mark TE-54b:

### TE-54c Script: the literal form as plain text

Gives up: the entities, once the line is changed in the Doc: it comes back as a real tag, which the next push drops.

Not measured: what Google's import shows for the entities; the tool sends them as written.

Before &lt;script&gt;alert(12)&lt;/script&gt; after.

Mark TE-54c:

## TE-55 HTML block

Question: how should a block of HTML reach the Doc? Every push of a file that holds one is a whole replace.

The literal form as plain text is written with entities, `&lt;` for `<`: a written `\<` is dropped before the push.

### TE-55a HTML block: its text alone (today)

Gives up: the tags and the style, and the edit path for the whole file.

<div style="color:red">Text in a div</div>

(end of the TE-55a example)

Mark TE-55a:

### TE-55b HTML block: the literal form in a code span

Gives up: the colour, which the Doc does not show; the source shows in monospace.

`<div style="color:red">Text in a div</div>`

Mark TE-55b:

### TE-55c HTML block: the literal form as plain text

Gives up: the colour in the Doc; and once the line is changed there it comes back as the HTML block itself.

Not measured: what Google's import shows for the entities; the tool sends them as written.

&lt;div style="color:red"&gt;Text in a div&lt;/div&gt;

Mark TE-55c:

## TE-56 A details block

Question: how should a `<details>` block reach the Doc? Google has nothing that folds.

The literal form as plain text is written with entities, `&lt;` for `<`: a written `\<` is dropped before the push.

### TE-56a Details: one paragraph of its text (today)

Gives up: the tags, and the line between the summary and the hidden text: the Doc's form is one paragraph.

<details>
<summary>The summary line</summary>

The hidden paragraph.

</details>

(end of the TE-56a example)

Mark TE-56a:

### TE-56b Details: the literal form, tags in code spans

Gives up: nothing of the text; the three tag lines show in monospace and the hidden paragraph as it is.

`<details>`

`<summary>The summary line</summary>`

The hidden paragraph.

`</details>`

Mark TE-56b:

### TE-56c Details: the literal form as plain text

Gives up: the folding; and a tag line changed in the Doc comes back as the tag itself.

Not measured: what Google's import shows for the entities; the tool sends them as written.

&lt;details&gt;

&lt;summary&gt;The summary line&lt;/summary&gt;

The hidden paragraph.

&lt;/details&gt;

Mark TE-56c:

## TE-57 HTML comment on lines of its own

Question: should the Doc show a comment the file holds? Written as `<!-- a note to myself -->`.

The literal form as plain text is written with entities, `&lt;` for `<`: a written `\<` is dropped before the push.

### TE-57a Comment: in the file only (today)

Gives up: the comment in the Doc, where nothing shows between this line and the end line below.

<!-- a note to myself -->

(end of the TE-57a example)

Mark TE-57a:

### TE-57b Comment: the literal form in a code span

Gives up: the hiding; the comment shows in the Doc in monospace.

`<!-- a note to myself -->`

Mark TE-57b:

### TE-57c Comment: the literal form as plain text

Gives up: the hiding; and once changed in the Doc the line comes back as a real comment, which the Doc then loses.

Not measured: what Google's import shows for the entities; the tool sends them as written.

&lt;!-- a note to myself --&gt;

Also not measured: how the tool reads the Doc's line, which looks like a comment to it.

Mark TE-57c:

## TE-58 HTML comment inside a line

Question: a comment that starts inside a line is sent to the Doc as it is. What should the Doc show of it?

Text before <!-- a comment inside a line --> and text after.

Mark TE-58:

## TE-59 Diagram fence

Question: a mermaid fence shows in the Doc as its source lines, not as a diagram. Good enough?

```
graph TD;
    A-->B;
```

Mark TE-59:

## TE-60 Math

Question: math shows in the Doc as its source, and comes back as written. Good enough?

Inline math $\sqrt{3x-1}$ in a sentence, and $5 for a coffee that is not math.

$$
a_k^2 \leq b
$$

Mark TE-60:

## TE-61 Emoji shortcodes

Question: once the line is changed in the Doc, `:tada:` comes back as the emoji itself. Content changed?

Shortcodes :tada: and :+1: beside the characters 🎉 and 👍.

Mark TE-61:

## TE-62 Colour chips

Question: do colour values in code spans survive as any code span does?

Colours `#0969DA` and `rgb(9, 105, 218)` in a line.

Mark TE-62:

## TE-63 Mentions, issue references and commit ids

Question: do the three stay plain text, with no backslash added in the file?

A mention @octocat, an issue #1 and a commit 16c999e8c71134401a78d4d46435517b2271d6ac.

Mark TE-63:

## TE-64 Text typed in the Doc after a bold line

Question: a line typed in the Doc under a bold line takes its bold. Should that bold come back to the file?

In the Doc: put the cursor at the end of the bold line below, press Enter, type a few words and sync.

**A bold line.**

Mark TE-64:

## TE-65 A comment made in the Doc

Question: does a comment made in the Doc stay on its text after a sync that changes the file?

In the Doc: add a comment on the paragraph below, change any other case in the file and sync.

A paragraph to comment on.

Mark TE-65:

## TE-66 A heading written all in bold

Question: the tool strips the stars of a heading whose whole text is bold, so the Doc gets a plain heading. Fine?

Written as `#### **A heading written all in bold**`. A heading bold in part keeps its stars.

The first sync that writes the file drops the stars from the example in the file itself.

#### A heading written all in bold

Mark TE-66:

## TE-67 Hard line break written with a backslash

Question: should a line ending in a backslash break the line in the Doc, as one ending in two spaces does (TE-19)?

The tool keeps the backslash and adds two spaces after it for the push, so it is no longer the line's last character.

Not measured: what Google's import shows; the backslash may show as a character, before the break the two spaces make.

A line that ends in a backslash\
and the line after it.

Mark TE-67:

Read-only Footer For Sync

* md2gdoc sync last change: 2026-12-04 01:28pm PST
* `tests/test-examples.md`
* https://docs.google.com/document/d/1YdndBzepUVgEv59BB0ArapvzLGhOyTlCd6EkqDsd44U/edit?usp=drivesdk
