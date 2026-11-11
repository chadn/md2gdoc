---
status: accepted
date: 2026-11-10
---

# PD-003 - A file group syncs as one joined text, rebuilt at every run

Related: PG-01, PG-02, PD-001, PD-002, PT-044

## Context and problem

Chad asked for two or more markdown files tracked together with a single Google Doc (PLR-20261110-01) and widened
PG-01 to say so (PLR-20261110-02). The tool syncs one file with one Doc: one state file, one merge base, one footer.
PD-002 kept "one file per command for now" and asked only that the state file's shape not block a list. The question
is how several files share one Doc without a second sync engine, and what tells the files apart inside the Doc, where
a reader can delete or move anything.

## Considered options

- A. One Doc tab per file. The Docs API reads and writes tabs, but the markdown export and import this tool rests on
  (PD-001) are one text per Doc, and nothing in Google's Drive export pages says where a tab starts in it (not
  measured here), so the merge would have to read and write through the Docs API alone, without the export PD-001
  made the push guard and the merge base.
- B. One markdown file holding all the others, kept on disk between runs, synced with the Doc as today, and a
  second sync between it
  and the files (Chad's first shape). Two syncs in a row need two merge bases and two places a conflict can stop, and
  that file is a third copy that can drift from both.
- C. The same text, the *joined text*, never kept: joined from the files when a command starts, synced with the Doc by
  the one merge, split back into the files when the command writes. The files are a view of the text the engine
  already handles.
- For the boundary inside the Doc, under B or C: an HTML comment, which the Doc cannot hold
  ([docs/features.md](../../docs/features.md), the HTML comments row); a heading per file, which lands in the Doc's
  outline and competes with the files' own headings; a plain paragraph with a fixed opening, as the footer has.
- For the first file, under C: a mark of its own, so every file is named where it starts, or none, so the Doc opens
  with the first file's text.

## Decision

C, with a paragraph as the boundary and none before the first file.

- **File group.** `init FILE MORE...` names the files. The first is the _lead file_: its state file holds the
  group's one Doc id, snapshot and `local`, and a `files` list of the others, each a path relative to the lead
  file's folder. Every later command names the lead file alone. A state file without `files` is a group of one, which
  is every state file written before this decision; nothing migrates.
- **File mark.** In the joined text, and so in the Doc, each file after the lead file opens with a paragraph
  `md2gdoc file: ` and its path from the list as a code span, a blank line on each side. The files never hold a mark;
  it is written at the join and removed at the split.
- **One merge.** The joined text is what every command reads as the file, so the snapshot, `local`, the merge, the
  two forms and the push work on it unchanged, and a conflict stops the sync as before, its markers landing in the
  file whose lines they are.
- **Marks changed in the Doc stop the command.** `pull`, `sync` and `init --doc` compare the marks in the Doc with
  the marks of the last sync before anything is written; a mark deleted, renamed, doubled or put in another order is a
  refusal, exit 3, with the Doc's version history as the way back. A mark moved up or down between its neighbours
  cannot be told from text typed beside it, so the lines it passed become the other file's. Text typed above the
  first mark is the lead file's, which is why the lead file has no mark: the top of a Doc is where people type.
- **A file that cannot be joined stops the command.** A file that holds a line opening with the mark, or opens a
  fenced block or an HTML comment it never closes, would swallow the next file's mark; the command names the file and
  writes nothing.
- **Footer.** The Doc has one, naming the lead file. Each file has its own, naming itself, and a file's footer is
  refreshed only when that file's text is written, so a change in one file does not touch the others.

## Consequences

- PD-002's "one file per command" clause is amended by the lead file: a command still names one file, and the state
  file's shape took the list as that clause required.
- A group's files are written one after another, not as one step: a failure between two writes leaves the earlier ones
  written and the state file as it was, so the next sync should read them as local changes; no test stops a write
  halfway.
- Adding or removing a file is an edit of `files` in the state file; the next `push` or `sync` carries it to the Doc
  as any other local change. No command does it. A file taken out while the Doc changed inside it is a refusal:
  the edit is undone, the sync run, the edit made again.
- A command naming a file of a group other than the lead file is told the lead file's name, found by reading the
  state files in that file's folder and, in a repository, the folders above it; `init` refuses a file a group
  found that way already holds.
- The lead file cannot change without a new `init`, since the state file is named after it.
- A Doc reader sees no name above the lead file's text; the footer names it.
- Option A stays open if tabs ever reach the markdown export.
