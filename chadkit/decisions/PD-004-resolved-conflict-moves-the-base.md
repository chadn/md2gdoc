---
status: accepted
date: 2026-12-04
---

# PD-004 - After a conflict the base moves to the Doc's text, and the Doc's changes a file lacks are put back

Related: PG-01, PG-04, PD-001, PT-070, PT-068, PLR-20261204-01

## Context and problem

When both sides change the same place differently, `sync` writes both versions to the file between markers and pushes
nothing. Chad removed the markers, kept the lines he wanted, and ran `sync` again: the same conflict, three times
(PLR-20261204-01). The state file still held the text from before the conflict as the merge's base, and the Doc still
held its change, so the three-way merge met the same three texts and could only say conflict again. Only a file left
holding the Doc's version exactly got through.

The file the conflict sync writes is not the file that went in: it holds the markers, and also every change of the
Doc's that did not conflict. So the next sync does not merge two independent edits of the base. It merges the Doc's
changes with a file that already holds most of them, and a three-way merge from the old base is not stable there.

## Considered options

- A. Move the base when the conflict is written: the Doc's text as `snapshot`, the Doc's changes carried onto the
  file's form as `local`. The next sync sees a Doc that did not change and a file that did, and pushes the file. It
  is what git does with a merge, and it is stable, since the file is compared with a text it was made from. But the
  base then says the file took every change of the Doc's. A person or an agent that answers the markers by restoring
  the file, or writing it again from its own source, has a file without those changes; the next sync reads that as
  the file deleting them and deletes them from the Doc, with no word.
- B. Leave the base, and remember each place written with markers; at the next sync a place that would conflict and
  was remembered takes the file's lines. Built first, and the gate refused it (PLR-20261204-02): merging the old base
  again with a file that already holds the Doc's other changes wrote a line the Doc had added twice, on both sides,
  and marked a new conflict at a place the first sync had merged cleanly, in about one conflict in twenty of a random
  trial. Each could be patched in the merge; the cause, merging the tool's own output a second time from the old
  base, would stay.
- C. A command, `sync --mine` or `resolve`, that says the file is the answer. One more thing to know at the moment
  the tool has just stopped, and `push --force` is that command already for someone who wants the whole file to win.
- D. A, with its fault answered before the base moves: at the next sync, each change of the Doc's that the conflict
  sync merged into the file without a conflict, and that the file no longer holds, is put back into the file first.
  The lines kept at a marked place are never touched by that.

## Decision

D. When a sync writes markers it keeps in the state file, under `pending`: the Doc's text of that moment in both
forms, `local` and `snapshot`; and `steps`, one pair of texts for each conflict sync since the last sync that
completed: the file as that sync read it, and what its merge made of it with the file's own lines at every marked
place. The differences inside a pair are exactly the Doc's changes that merged without a conflict. The state's own
`local` and `snapshot` stay the old base. At the next sync of a file without markers:

1. for each pair, a change inside it is put back into the file's text where the file holds that place as the first
   text of the pair did, so as the file was before the conflict sync wrote it; a file that holds the change already
   is left as it is, and nothing is put back where a line would then stand more often than either text held it;
2. the pending texts become the base, and the sync goes on as any sync does: the file's differences from the Doc's
   text are the file's changes and are pushed, and whatever the Doc changed since the conflict is merged with them,
   a conflict again where the two meet, which adds a pair.

`pending` is written only when the markers are written, so not by a dry run and not by an unattended run, and is
dropped when a sync completes, or a pull or a push writes the state.

First written with rule 1 as "where the file still holds the base's own lines". The build showed that wrong
(PT-070, work file): a marked place of several lines often holds lines the file never changed, and they read as base
lines the Doc's change was owed to, so nearly half the files answered with the file's own version were changed.
Comparing with the file as the conflict sync read it does not have that fault, and can tell a marked place put back
as the base had it from a place nobody touched.

## Consequences

- A sync after the markers are removed sends to the Doc what the file holds at each marked place: the file's
  version, the Doc's, lines written new, or the lines from before both changes.
- A file restored to what it was before the markers keeps the Doc's other changes, by rule 1, and its own lines at
  the marked places; the Doc's version there is replaced, and is in the Doc's version history. The tool cannot tell
  a considered answer from a restored file.
- Given up: in a file restored and then edited, a change of the Doc's that adds or drops a line right beside a line
  the file changed is not put back, and the push then takes it out of the Doc with no word.
- A line the Doc added and the person deleted while resolving comes back once, by rule 1; deleted again after that
  sync, it is a change of the file's like any other.
- The merge takes one more argument, a side to take at each conflict in place of the markers, so the second text of
  a pair is made by the merge and not by reading the markers back.
- The property the tests hold, on random texts: after a conflict, whatever is kept at the markers, the next sync
  marks nothing, writes no line more often than the texts that went in held it, leaves both sides the same, and a
  third sync finds them in sync. On texts of one line repeated many times a few answers in ten thousand came back
  changed (PT-070, work file).
- A state file written by an older script has no such key and behaves as before.
