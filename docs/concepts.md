# Key concepts

Read this before your first sync, so that nothing md2gdoc does surprises you. An _md_ is a markdown file md2gdoc
syncs; a _gdoc_ is the Google Doc it is connected to.

## Google can only replace a whole gdoc

Google's APIs take markdown only to write a whole gdoc, never part of one
([the API constraint](design.md#the-api-constraint)). So md2gdoc edits the gdoc with low-level requests instead, and
sends only those it has seen Google apply in that place. An edit it cannot write that way is refused, not guessed.

## Two ways to write the gdoc

| | Edits (the default) | The whole replace (only when you ask) |
|---|---|---|
| What is sent | requests that change the text in place; else the smallest list, table or run of paragraphs holding it, written again (the block rewrite) | the whole md; Google writes the gdoc again, same link |
| Comments | stay; in a block written again, written again on their words by you | written again as new ones by you, naming the author; one whose text changed is left behind |
| Formatting set in the gdoc | stays; an edit that would lose it is refused, though a few edits lose it without warning | lost |
| Heading links | stay; a heading written again gets a new one | every one new |

The whole replace also leaves a version history that no longer shows what changed, and drops tabs and
non-breaking spaces typed in the gdoc, a gdoc edit made between md2gdoc's last read and its write, and what
Google's import drops of the md ([features.md](features.md)). One edit looks different: a `[ ]` open task made
`[x]` completed in the md shows in the gdoc as an open box with the text `[x]` before its words
([limits.md](limits.md#task-lists)).

## When an edit is refused

`sync`, `push` or an unattended run exits 3 and writes nothing: not the md, not the gdoc, not the state file
`FILE.gdoc.json`. The message names the block and why. Then pick one:

- undo the edit, or make it in smaller steps: [limits.md](limits.md) lists what is refused and similar edits that work;
- `md2gdoc sync --replace FILE`: the whole replace, this run only;
- `avoid_whole_replace: false` in `config.yaml`: the whole replace every time instead of a refusal, unattended runs
  too ([README, Usage](../README.md#usage) says where the file is and how to set it for one md).

`--edits-only` changes nothing here while `avoid_whole_replace` is `true`, the default: md2gdoc already refuses rather
than replace. Where it is `false`, an edits-only md keeps refusing. `--replace` still replaces, once.

## Both sides are editable

- `md2gdoc sync FILE` brings the gdoc's changes into your md's own lines, merges them with yours and writes the gdoc;
  what the gdoc cannot hold, such as an HTML comment, stays in the md.
- A line changed differently on both sides, or a gdoc change sync cannot carry, such as an image added there, is a
  conflict: the md gets both versions between `<<<<<<< api-edited` (the md's) and `>>>>>>> hand-edited` (the gdoc's),
  nothing goes to the gdoc, exit 2. Remove the marker lines, keep the lines you want, and sync again.
- `push` (md to gdoc) is refused while the gdoc has changed since the last sync; `pull` (gdoc to md) while the md has,
  unless given `--force`.
- A pending suggestion in the gdoc stops `pull`, `push` and `sync`, exit 3, until you accept or reject it there.
- Both sides end with md2gdoc's footer, the heading `## Read-only Footer - DO NOT EDIT BELOW` and three lines under
  it: the time of the last change, the md's path and the gdoc's link. A write refreshes it, and it never counts as a
  change; `--no-footer` on `init` leaves it out. An earlier md2gdoc's footer, whose label is the paragraph `Read-only
  Footer For Sync`, gets the heading at each side's next write for an edit, except in a gdoc whose body ends in a code
  block, which keeps the old label until it ends otherwise.

## Rules 1: an older md, or the Docs API off

`rules` in `FILE.gdoc.json` is 2 for an md `init` makes, and this page is about that md. An md of rules 1 was synced by
release 0.1.0, or made by `init` with the Docs API off ([setup.md](setup.md), step 2). There an edit md2gdoc cannot
make in place takes the whole replace, not a refusal, and with the Docs API off every push does. Its first `sync`,
`push` or unattended run that finds the gdoc as the last sync left it, the Docs API on, makes one announced whole
replace from the md as written and turns it into rules 2, the md kept as it is but for its footer: the upgrade, to
md2gdoc 0.2.0's way of syncing. Being a whole replace, it is made only where asked: while `avoid_whole_replace` is
`true`, the default, such a run not given `--replace` is refused, exit 3, nothing written on either side, and names the
two ways on, `md2gdoc sync --replace FILE` once, or `avoid_whole_replace: false`. Where the gdoc changed, md2gdoc
0.1.0's way merges it first and writes the md again as Google's markdown export gives it, the run printing the diff
of that write, and the upgrade follows once both sides are in sync. An edits-only md waits for a run given `--replace`.
