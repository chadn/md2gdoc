# Goals

## PG-01 - Two-way sync of one or more markdown files with one native Google Doc

Either side may add a line, edit it, or tick a task done, and gets its change back after a sync. A true conflict
is shown and stops the sync; it is never resolved silently. The text on either side is never lost: what a sync
replaces stays restorable from that side's history.

## PG-02 - Runs for anyone, on any desktop

One file that any person or agent downloads and runs on their own desktop, set up from its own help alone, asking
for the least access to Google the chosen job needs, and running unattended and deterministically.

## PG-03 - Quality assured, audited, and improving

Every change is independently examined before it lands, and what the examination finds is recorded
as evidence rather than fixed silently. The evidence has two uses: it stops defects reaching
adopters, and it shows where the checks themselves fall short, so the checks improve from their own
record.

## PG-04 - Markdown fidelity is proven and documented

The markdown features people use most survive the round trip. Which ones do is proven by fixtures, not assumed,
and which ones do not is written where a user looks before syncing a file. While the option
`avoid_whole_replace` is true, its default, a push, pull or sync ideally never replaces the whole gdoc: on an md of
rules 2 it refuses an edit it cannot write without one, and [docs/limits.md](../docs/limits.md) lists the refusals
known; a run given `--replace`, the one take-over of an md synced by 0.1.0, and an md still of rules 1 replace it
whole (PLR-20261222-01). A push, pull or sync never changes text on its own on either side, the md2gdoc footer and
markers aside, however many times an md goes there and back. It changes formatting only in and around an edit; where the
other side cannot show an edit as is, a workaround carries it in a different form with the same text (PLR-20261211-02).

## PG-05 - Correct, current and unambiguous

Every file here, the docs, the tests and the comments in the code, describes the current state, and no statement a
change made false is left standing. A log record or a decision record keeps the facts of its day, told in
today's words, and a correction to it is dated and visible, never a silent rewrite. Every concept goes by the one name
[language.md](language.md) gives it, so a search finds all of it and a reader never weighs whether two words mean one
thing. A reader, human or AI, acts on what is written without checking the code or the Doc first. This rules out
history narrated as state and a stale mention left for later; it costs a sweep of the tree at every change.
