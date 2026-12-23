# Examples

Here are common markdown features
https://github.com/chadn/md2gdoc/blob/main/docs/examples.md

- The gdoc, the Google Doc this md file is synced with: https://docs.google.com/document/d/1V4f-9UCE8j2C7oef-V-RKTjMya0E7ErlJuT6gVNtdIk/edit?usp=drivesdk
- Before a first sync: [Key concepts](https://github.com/chadn/md2gdoc/blob/main/docs/concepts.md), the two ways
  md2gdoc writes a gdoc and why it refuses some edits

Read the md and the gdoc side by side: GitHub shows each section rendered, its Code view the markdown, and the gdoc
shows what a sync made of it. Under Workarounds, the gdoc shows a feature otherwise than GitHub does, or a later md
edit of it is refused.

## Lists

1. Numbered list
2. Again
3. etc

- bullet
- points

dash lists

- bullet
- points

In the gdoc the numbered and bullet lists above stand with no blank line between; the md keeps its blank line
([limits.md](https://github.com/chadn/md2gdoc/blob/main/docs/limits.md#lists)).

## Headings

### A level 3 heading

#### A level 4 heading

## Text styles

Text in **bold**, in *italic*, in ~~strikethrough~~, as `a code span` and as [a link](https://github.com/chadn/md2gdoc).

## Nested lists

- a bullet
    - a nested bullet
        - nested again

1. a numbered item
    1. a nested numbered item

## Task lists

- [ ] an open task
- [x] a completed task

A `[ ]` open task you later make `[x]` completed in the md shows in the gdoc as an open box with the text `[x]` before
its words ([limits.md](https://github.com/chadn/md2gdoc/blob/main/docs/limits.md#task-lists)).

## Quote

> A quote.

## Horizontal rule

---

## Escaped characters

\*not italic\* and R\&D

GitHub and the gdoc both show `*not italic*` and `R&D`, without the backslashes; the md keeps them.

## Soft line breaks

One line
and the next line.

GitHub and the gdoc both show the two lines as one; the md keeps its line break.

## Workarounds

[limits.md](https://github.com/chadn/md2gdoc/blob/main/docs/limits.md) lists, for each, the later md edits md2gdoc
writes and those it refuses.

### Fenced code

```python
def hello():
    return "world"
```

The gdoc shows the lines as a code block, in monospace; the md keeps its fence and the language tag, which Google
names its own way (`python` is `py`). A later change of the tag to another language is refused, and a code block added
later is refused or written as plain text
([limits.md](https://github.com/chadn/md2gdoc/blob/main/docs/limits.md#code-blocks)).

### Table

| Fruit | Count |
| --- | --: |
| apple | **3** |
| pear | 5 |

The gdoc holds the table, bold cells and the `--:` right alignment included; a later change of a column to `:-:` or
`--:` is refused ([limits.md](https://github.com/chadn/md2gdoc/blob/main/docs/limits.md#tables)).

### Alerts

> [!NOTE]
> Useful information.

The gdoc shows it as a quote that starts with the text `[!NOTE]`, not as an alert.

### Math

Inline $\sqrt{3x-1}$ in a sentence.

A $5 coffee.

The gdoc shows the math's source as text, not the formula, and the price as written.

Read-only Footer For Sync

* md2gdoc sync last change: 2026-12-23 10:09am PST
* `docs/examples.md`
* https://docs.google.com/document/d/1V4f-9UCE8j2C7oef-V-RKTjMya0E7ErlJuT6gVNtdIk/edit?usp=drivesdk
