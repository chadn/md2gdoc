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

The markdown features people use most survive the round trip. Which ones do is proven by tests, not assumed,
and which ones do not is written where a user looks before syncing a file. md2gdoc changes only what was edited:
it never changes text on its own on either side, the footer and markers it writes itself aside, however many times
an md goes there and back, and it changes formatting only in and around an edit. The one exception is replacing the
whole gdoc: ideally md2gdoc never does it unless the user asks for that, and where it cannot write an edit without
doing so, the user chooses whether it refuses or replaces (PLR-20261224-04).

## PG-05 - Correct, current and unambiguous

Every file here, the docs, the tests and the comments in the code, describes the current state, and no statement a
change made false is left standing. A log record or a decision record keeps the facts of its day, told in
today's words, and a correction to it is dated and visible, never a silent rewrite. Every concept goes by the one name
[language.md](language.md) gives it, so a search finds all of it and a reader never weighs whether two words mean one
thing. A reader, human or AI, acts on what is written without checking the code or the Doc first. This rules out
history narrated as state and a stale mention left for later; it costs a sweep of the tree at every change.
