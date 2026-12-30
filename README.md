# md 2 gdoc

Tool for 2-way sync between md files and google docs.

- Single python file, nothing else needed except Google Cloud config
- Designed to be used by both people and ai agents
- [Key concepts](docs/concepts.md) to read before your first sync: the two ways md2gdoc writes a gdoc, and why it
  refuses some edits
- [Features](docs/features.md) are well documented - clearly found, clearly explained, tested, and
  [examples](docs/examples.md).

Not every md edit can reach the gdoc as an edit. Google gives no way to write markdown into part of a gdoc, only to
replace the whole gdoc, so md2gdoc writes a smaller change by low-level requests and sends only those it has seen
Google apply in that place ([the API constraint](docs/design.md#the-api-constraint)). On an md of rules 2, which
`init` makes, an edit md2gdoc cannot write that way is refused, nothing written: `md2gdoc sync --replace FILE`
replaces the whole gdoc once, `avoid_whole_replace: false` (Usage, below) every time, and
[docs/limits.md](docs/limits.md) lists what is refused and the similar edits that work.

## Install

One file, [md2gdoc.py](md2gdoc.py), for Windows, macOS and Linux with Python 3.12 or later. Pick one way:

```text
curl -O https://raw.githubusercontent.com/chadn/md2gdoc/main/md2gdoc.py    # the one file, then
uv run --script md2gdoc.py --help                                           # uv installs its three dependencies

uv tool install git+https://github.com/chadn/md2gdoc                        # or: the command md2gdoc on PATH
md2gdoc --help                                                              # --version: which version it is

pip install google-api-python-client google-auth-oauthlib google-auth-httplib2   # or: plain Python
python md2gdoc.py --help
```

Then the one-time Google setup in [docs/setup.md](docs/setup.md): a Cloud project of your own, an OAuth client of type
Desktop app, its JSON saved as `client_secret.json` in the profile folder (see Files below). The first command that
needs Google opens a browser once; after that the token refreshes itself and the script runs unattended.

## Usage

```text
md2gdoc init tasks.md      # create the Doc from the file, write tasks.md.gdoc.json, print the link
md2gdoc init notes.md --doc ID  # attach a new file to the Doc with that id; needs a --scope drive profile
md2gdoc init tasks.md notes.md plan.md  # one Doc for several files, a file group; later commands name tasks.md
md2gdoc sync tasks.md      # merge both sides' changes since the last sync: write the file, push the Doc
md2gdoc status tasks.md    # which side changed since the last sync
md2gdoc push tasks.md      # write the file's changes to the Doc; refused when the Doc changed since the last sync
md2gdoc pull tasks.md      # write the Doc's content to the file; refused when the file changed, unless --force
md2gdoc auto tasks.md "daily 3am"  # sync it on a schedule (macOS); or a crontab line, "0 3 * * *"
md2gdoc auto tasks.md      # its schedule, the next run, the last run and its result; --off removes it (macOS)
md2gdoc auto --list        # every md2gdoc schedule on this machine (macOS)
md2gdoc --help             # all of this, plus the setup steps
```

On every command: `--dry-run` says what would happen and changes nothing; `--json` prints one JSON object instead
of prose, for agents and scripts ([docs/agents.md](docs/agents.md) has the fields and a Claude Code hook recipe);
`--account NAME` picks the profile; `--scope drive.file` (the default) or `--scope drive`, on every command but
`auto`, chooses the Google scope at
a profile's first login. `init` also takes `--name` (the Doc's title) and `--folder` (a Drive folder id); `pull`
takes `--force`.

Every synced file and its Doc end with a footer: the heading `## Read-only Footer - DO NOT EDIT BELOW`, a Heading 2
in the Doc, then a `*` bullet list of three items, `md2gdoc sync last change: 2026-10-30 09:43am PDT` (the machine's
clock and zone), the file's path from the repository root in backticks (the path as given when no repository holds
it), and the Doc's link; a search for `md2gdoc sync` finds every synced file. Whichever command
writes a side for a change refreshes that side's footer (a renamed file's path line too), so after a change made only
in the Doc the file's time is the newer; the footer never counts as a change, and a line a tool appends after it is
kept and the footer moves back to the end. The three bare paragraphs md2gdoc wrote as the footer before the list are
no longer read as a footer: in a file or Doc that still holds them they are text, like any other line, and a write
that adds the list footer leaves them where they stand; to remove them, delete them from the file and sync.
A footer an earlier md2gdoc wrote, whose label is the paragraph `Read-only Footer For Sync`, is still read, and each
side gets the heading the next time md2gdoc writes it for a change: the file at its next write, the Doc at its next
write for an edit; a sync with nothing to do changes neither. In the Doc the old label stays while the body ends in a
code block, since a heading right under a code block would stop md2gdoc deleting that block later; the Doc gets the
heading at a write after its body ends in something else. A footer the Doc gets again, after a person deleted it
there or `--no-footer` was taken back, goes in under the old label first and gets the heading at the Doc's next
write for an edit. A file last synced by md2gdoc 0.1.0 keeps the old label on
both sides until its upgrade (`sync --replace`, below) and gets the heading at its first write for an edit after it.
The heading's level is yours to change to 1, 3, 4 or 5 on either side: each side keeps its own, and only the words
must stay.
`--no-footer` on `init`, `pull`, `push` or `sync` turns it off for that file, which the state file remembers.
On a file of rules 2 (below), the footer added or taken away is a block of its own; until md2gdoc can rewrite it, the
Doc's footer stays as it is, the rest of the change is written, and each push that writes a change says so and tries
again.

Several files can share one Doc as a file group: `init FILE MORE...` puts `FILE`'s text first and each other file's
under a paragraph `md2gdoc file: PATH`, its file mark, with `PATH` from `FILE`'s folder. Every later command names
`FILE` alone and reads and writes the whole group, and `FILE.gdoc.json` is the group's one state file. A change in
the Doc lands in the file whose part it is in, text typed above the first file mark is `FILE`'s, a conflict is marked
in the file whose line it is, and a file whose text did not change is not written. A file mark deleted, renamed,
doubled or put in another order in the Doc stops `pull` and `sync`, exit 3, until it is put back, which the Doc's
version history can do; a mark moved up or down hands the lines it passed to the file on its other side.
A file that holds a line starting with `md2gdoc file: `, indented or not, or opens a fenced block or an HTML
comment it never closes,
cannot be in a group, and the command says which file; so does a command that names a file of a group other than
`FILE`, or an `init` naming a file a group already holds. To add or remove a file later, edit `files` in the state
file: the next `push` or `sync` carries it to the Doc, and when the Doc changed inside a file being taken out, sync
before the edit. Each file has its own footer, refreshed when that file is written; the Doc has one, naming `FILE`.

A sync keeps the file's own text where the Doc did not change it: the Doc's changes are carried into the file's own
lines, so an HTML comment, which the Doc cannot hold, and the file's own line breaks and blank lines stay. A Doc change
that cannot be carried that way (an image or a footnote added in the Doc, a change to front matter or an HTML block) is
written to the file as a conflict, below; where only the Doc changed and the file loses nothing the Doc cannot hold,
the change is written in the Doc's form instead. A change made in the file is edited into the Doc, or refused where
it cannot be (below); `--replace` sends the file as written, a whole replace. Where a file of rules 2 (below) ends in
a code block or comment it never closes, the text sent is closed there, so the footer stays out of it; the file is not
changed. `pull --force` takes the Doc's side
where both changed. On a file of rules 1 (below), the
lines right around a Doc change take the Doc's shape, and `pull --force` writes the Doc's text as it is.

A conflict, the same line changed differently on both sides, or on a file of rules 2 a Doc change the sync cannot
carry, is written to the file between `<<<<<<< api-edited`
(the file's version) and `>>>>>>> hand-edited` (the Doc's); nothing is pushed, and `sync` and `push` exit 2 until it
is resolved. To resolve it, remove the marker lines and keep the lines you want, either version or your own; the next
`sync` sends what the file holds there to the Doc. If the Doc changed at that place again in between, the place is
marked again with the Doc's new version. A conflict stops once: a file written again whole after it, by a script or
an agent, is the answer like any other, and its lines replace the Doc's at the marked places with no further word.

`auto FILE WHEN` gives a file a schedule, so it is synced with nobody there: on macOS it installs the schedule,
on Linux and Windows it prints the line to add by hand. `WHEN` is one of
`daily 3am`, `every day at 3:30pm`, `daily 15:30`, `weekdays 9am`, `weekends 10am`, `mon,thu 6pm`, `hourly`,
`every 2 hours`, `every 15 minutes`, or the five fields of a crontab line, `0 3 * * *`. Inside a crontab line a month
or a day of the week may be one name, `jan` or `mon`, never a list or a range of names, `mon-fri`, and a step is at
most its field's range, so `*/70` is refused; `@daily` and any phrase not listed here are refused, never guessed.
On macOS it installs a launchd agent for the file, a plist in `~/Library/LaunchAgents`, replacing the one the file
had, and prints the next run's time; a file group is scheduled by its lead file. The schedule runs only while you
are logged in
([Apple's guide](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html)),
and a time the Mac sleeps through runs once at the next wake, by `launchd.plist(5)`. No run here has shown the
wake yet. On the one Mac tried, after its time zone changed (macOS changes it itself when you travel),
launchd went on reading schedule times in the old zone, so runs came three hours off the time printed; ending your
own copy of the process that times them, `pkill -u $(id -u) -x UserEventAgent`, which macOS starts again, put them
right, and logging out and in should do the same and was not tried. Check `md2gdoc auto FILE` after the first time.
Refused on macOS: a minute field of
`*`, a day of the month together with a day of the week unless one of them is `*` or `*/1` (cron runs `0 0 */2 * 1`
only when both days match, launchd when either does), and a line that lists more than 600 combinations of
minutes, hours, days and months. macOS privacy protections apply to a launchd job and may keep a run from a file in
a folder macOS protects (`launchd.plist(5)`, CAVEATS);
[Apple's page](https://support.apple.com/guide/mac-help/control-access-to-files-and-folders-on-mac-mchld5a35146/mac)
on access to files and folders names Desktop, Documents and Downloads; no run has tried one.
On Linux and Windows it installs nothing: it exits 1 and prints what to add by hand, the line for your crontab, or
on Windows the `schtasks` command for a daily or weekly time, an hourly step that divides 24 or a minute step that
divides 60, and for any other schedule only the program a task you make in Task Scheduler runs;
[Microsoft's page](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-create) says `schtasks` asks for a password unless one is given.
The unattended run, `auto FILE --run`, is a sync that
never opens a browser, so a token that no longer refreshes ends it with exit 1, and that on a conflict writes
neither the file nor the Doc and exits 2: `auto FILE` shows that result, and `sync FILE` by hand then writes both
versions to the file. After a conflict, or a token that no longer refreshes, every later run changes nothing until
you act, and nothing notifies you: check `md2gdoc auto FILE`. Google not reached is not that: the run tries once more
after 5 seconds, then exits 1, the token kept, and the next run tries again. Like any sync, on a file of rules 1
(below) the run is refused at every run while `avoid_whole_replace` is true, `refused_upgrade`, exit 3, nothing
written, since `auto` takes no `--replace`: run `md2gdoc sync --replace FILE` by hand once; with the option false it
takes the whole replace of the Doc when a change needs one, unless the file is an edits-only file,
which refuses it with exit 3 (`push --edits-only`, below); on a file of rules 2 a change it cannot write in place is
refused, exit 3, nothing written, unless `avoid_whole_replace` is false (below).
`auto FILE --off` exits 1 and keeps the plist when launchd still holds the job 5 seconds after unloading it.
Each run adds one line to `auto.log` in the profile's folder; a run that fails before md2gdoc starts, `uv` not
found, is only in `auto.out`. What
is tested and what no run has proven yet is in [docs/features.md](docs/features.md), Setup and access.

On a file of rules 1 (below), a push edits the changed lines in place, so comments and formatting elsewhere in
the Doc stay, and every heading
keeps its link. A diff that ticks a box, changes the nesting of a `-` list, or changes, adds or removes a table, code, a
quote, an image or a rule replaces the whole Doc instead: the comments are written again at their text, by you,
each naming its author,
and every heading gets a new link ([docs/features.md](docs/features.md), "Which push writes what", says which diffs
take the whole replace, why, and what to write instead). `push --edits-only`, remembered for the file, refuses such
a push and leaves the Doc as it is; `--replace` allows it once. A table or code block left as it is does not
get in the way: the lines around it are still edited in place, a paragraph added or removed right against it
aside; a file with a footnote or an HTML block is replaced at every push. `pull`, `push`, `sync` and `init --doc` stop
while
the Doc
holds a pending suggestion, since the export cannot tell one from the text and a whole replace would drop it; accept or
reject it in the Doc first. Without the Docs API the Doc goes unchecked, with a warning, and a push replaces it over any
([docs/setup.md](docs/setup.md), step 2). Rules 2, below, need the Docs API: with it off, `init` makes a file of rules
1 and says so in one line, and the file syncs as release 0.1.0 synced it, every push a whole replace, until, with the
API on, a `sync --replace` upgrades it (below).

Exit codes: 0 done; 1 usage, setup, state file or Google error, or a read of the Doc that did not settle; 2
conflict (also from `pull` on a file of rules 2); 3 refused, the other side changed since the last sync, a suggestion is
pending in the Doc, a file group's file marks changed in the Doc, or, on a file of rules 1, an edits-only file's
changes need the whole replace or its upgrade was not asked for (below); on a file of rules 2 also: a change md2gdoc
cannot write in place (below), the Doc
emptied of words since the last sync (`pull --force` writes the empty Doc
into the file, `sync --replace` the file into the Doc), Google refused the requests, or the Doc did not read as the file
after a write (the next `sync` merges what the Doc then holds).

The sync rules of [PD-005](chadkit/decisions/PD-005-one-reader-paired-texts.md), rules 2, are switched on
(`TAKE_OVER` in [md2gdoc.py](md2gdoc.py)): each side is compared only with its own last text, a change made in the Doc
is carried into the file's own lines, both sides' changes are merged with rules on units, and a writer edits inside a
code block, a table or a list by requests whose shape the round-trip record or the live run
([tests/roundtrip/live/README.md](tests/roundtrip/live/README.md)) proves; a box ticked in the file is written, by
default, as the text `[x] ` in the Doc's item. Any other change is written by rewriting the smallest block
that holds it, a list, a table, a code block or a run of paragraphs and headings
([PD-006](chadkit/decisions/PD-006-smallest-block-replace.md)), by requests proven the same way; a code block in that
block keeps the Doc's code block, its lines written inside it. A change that can be written neither way is refused:
exit 3, nothing written to the file or the Doc, the state file as it was, and the message names the block and the way
out, `md2gdoc sync --replace FILE`, which replaces the whole Doc. Refused today:

- a new code block, rule or quote, except right after a plain paragraph of one line, where it is written as its lines in
  plain text when they hold only letters, digits and `` ` = _ - > # * + . [ ] ``;
- after that, any file edit of those lines or that paragraph but a change of words, or a plain paragraph put in or
  deleted before or after the two; a Doc edit there that brings in other characters is a conflict;
- a code block's language changed;
- a block rewrite that holds a nested list, a table, a rule or a quote; a table put in between two plain paragraphs, or
  deleted whole, is written;
- a table's header row deleted, a row put in or deleted in a table with merged cells, a row put in under a header row
  with no row below it, and
  a row that would be deleted or given another row's words while it holds formatting set in the gdoc that the other rows
  do not all have, in place or in a rewrite; other rows put in or deleted are written, by a request that puts in or
  deletes the row where one is proven there, a new row's words cleared of the look the row beside it would give them,
  else by writing the row beside them again. A cell's changed words are written again in their cell where no smaller
  request is proven, and a comment on a word of that cell is then written again by you on the same words;
- a change that would lose formatting a person set in the Doc, such as a highlight, a font size or a centred paragraph:
  a formatted word moved, split or joined, moved and corrected in one edit, or replaced in a block rewrite, though a
  colour passes to the one word that replaces it; a formatted word deleted is no loss;
- a heading's first word changed where a person set the heading's font, size or colour, as in a Doc of one font;
- right after a ticked box (a box ticked in the Doc), new tasks put in together with a heading, or with a paragraph
  that is not the last thing put in, where a task comes before the last thing put in; new tasks alone are written;
- in a task list that holds a ticked box, a task added above the list's first one or moved to its top, and a `[?]` or
  `[/]` task deleted between two others; in a list with none, the list is written again, but not over an item that
  holds bold words, a code span or a link. Other tasks deleted or moved, and a ticked box made `[ ]` or `[-]`, are
  written;
- a task's mark changed between `[?]` or `[/]` and a box, a `[?]` or `[/]` task added, and a task added after one: to
  Google such a task is a plain bullet, not a box. Some of these edits are written in a list that holds no ticked box;
  the full list is [docs/limits.md, Task lists](docs/limits.md#task-lists);
- the first task put under a heading that has no list, and the text between two lists deleted so that they meet;
- a change of a paragraph that holds a code span opening or ending with a backtick, which Google's export writes
  otherwise;
- a change that would leave two paragraphs side by side with no empty one between, which Google's export reads as one;
- a change whose write would delete a link to a heading or bookmark made in the Docs editor, or put another link over
  it; a word changed in such a link's paragraph is refused so (measured on Google, one case);
- a change whose block rewrite reaches the footer while the Doc holds words typed after the footer;
- a change that needs a request not yet proven.

Edit by edit, what is refused and the similar edits that work: [docs/limits.md](docs/limits.md).

To have md2gdoc replace the whole gdoc instead of refusing such a change, set `avoid_whole_replace: false` in
`config.yaml`, or `"avoid_whole_replace": false` in an md's `FILE.gdoc.json` for that md alone, which comes first; it
is `true` by default. Then a `sync` or `push`, `auto FILE --run` too, writes the md to the gdoc as `--replace` does,
and says which change it could not write and why; with `--json`, `write` is `replace` and `refusal` holds the
refusal's `block`, `why` and `cause`, and a dry run says it would replace. That costs what any whole replace costs:
formatting set in the gdoc is lost, every heading gets a new link, the version history no longer shows what changed,
each comment is written again as a new one, tabs and non-breaking spaces typed in the gdoc are dropped, and an edit
made in the gdoc in the moment between md2gdoc's last read and its write can be overwritten; an unattended run does all
this with nobody watching. An edits-only md still refuses, and says so; but for the upgrade of an md last synced by
md2gdoc 0.1.0, which `false` lets the next sync make (below), no other refusal is changed.

Words typed in the file beside or over formatted ones can take their formatting, as in the Docs editor, and so does a
paragraph joined to a formatted one. A new paragraph or list item takes formatting that most of the body text beside it
has, headings aside, such as one font for the whole Doc, or that the one paragraph or item before it has at the end of
the Doc or of a list: after a last paragraph that is mostly highlighted, the new one is highlighted whole. A new heading
does not take the Doc's font, size or colour. A code span keeps the green Google gives code and words that are no
longer code lose it; where no proven request does that, the change is refused. A new code span gets the green where a
request for it is proven, else it is written without. Text a person coloured in exactly the green of code can lose it.
Formatting can still be lost or land on other words, with no warning, where a word or paragraph is both moved and
changed in one edit and the Doc holds the word more than once or still holds its paragraph, where the formatted word is
one of several equal words (`the`), where a piece is split off a
formatted paragraph, or where a table row with formatting of its own is given half of another row's words or
fewer. Formatting on white space alone is not checked, nor a table cell's alignment where its column's cells are all
aligned alike. A `-` list md2gdoc has to write again can show ➔ for its bullets.

Links to `https://`, `http://`, an `#anchor` or a relative target are written as the file holds them; Google stores a
relative target with `http://` before it, and md2gdoc reads it back as the file's. A `mailto:` link is written
too. A letter outside ASCII in a target is sent to Google in its `%` form, in a host name in its `xn--` form, and
comes back as the file spells it. A change that would write any other kind of link is refused, such as another
scheme (`ftp:`, `tel:`), an empty target, `//host`, `?q` alone, or an IPv6 host.

How many of the recorded file edits are refused on the model of a Doc is counted in
[tests/test-misses.md](tests/test-misses.md).
`init` makes a file of rules 2, synced md2gdoc 0.2.0's way. A file last synced by md2gdoc 0.1.0, which rewrote the md as
Google's markdown export gives it after a sync, is of rules 1; it is upgraded to 0.2.0's way once, by its first `sync`,
`push` or `auto FILE --run` that finds the gdoc as the last sync left it (the upgrade): that run writes the gdoc again
once from the md as written, whether the md changed or not, and leaves the md as it is but for its footer. Since that
is a whole replace, it is made only where asked: while `avoid_whole_replace` is `true`, the default, such a run not
given `--replace` is refused, exit 3, nothing written on either side, and says so, a dry run and `status` too;
`md2gdoc sync --replace FILE` upgrades the md once, and `avoid_whole_replace: false` lets the next sync do it. With
the Docs API off, below, the md is synced 0.1.0's way as before. Where the gdoc changed, a `sync` syncs the md
0.1.0's way first, with this version's fixes to it, which writes the md again as
Google's markdown export gives it: a backslash escape dropped, a table's alignment lost, a hard break's trailing spaces
taken off, a nested list indented by 4 spaces; the run prints the diff of that write, so you can put back what you want,
and upgrades the md once both sides are in sync (a `push` is refused then, exit 3). With the Docs API off the file is
not upgraded, and every `sync` that finds the md changed writes it again 0.1.0's way, the diff printed. The upgrade is
an announced whole replace with the comments put back, each written again by you naming its author; formatting made
by hand in the Doc is lost and every heading gets a new link, as with any whole replace, and the file is of rules 2 from
then on. `pull`, `status`, a dry run, a conflict or a refusal leave it of rules 1, and so does an edits-only file until
a run given `--replace`; the run prints why it did not upgrade it.

Files:

| File | Where | What |
|---|---|---|
| `FILE.gdoc.json` | next to `FILE` | the state file: Doc id, link, Drive version, both sides' text at the last sync, `pending` between a sync that marked a conflict and the next one that completes (the Doc's text of that sync, which the resolved file is then read against), `taking_over` (marks an upgrade in progress: in a state of rules 1 only, from the start of the upgrade to the state write that makes it rules 2; while it stands `sync`, `push` and `auto --run` finish the upgrade, but where the Doc may have changed since the interrupted run or the entry cannot be read they stop with exit 3 and write nothing, and the one way out is `sync --replace`, which sends the file to the Doc and overwrites whatever was changed in the Doc since the interrupted run, so copy that out of the Doc first; `pull` and `pull --force` refuse with exit 3, and `status` and `--dry-run` say to run `sync`), `rules` (1, the number of the normalizer's rules that wrote them, where a state file with a lower one is normalized again when read; 2 for a file of PD-005's rules, whose two texts are kept as read, nothing normalized), `footer` and `edits_only` where those options were given, `avoid_whole_replace` where you set it for that md, and for a file group `files`, the other files; commit it, so a clone syncs the same Doc |
| `config.yaml` | `<config>/` | the settings of every synced file, written with each option and its default at the start of the first `init`, `pull`, `push` or `sync` without `--dry-run`, before the command runs, so also by one that then fails (`status`, `auto` and a dry run only read it): `account`, `scope`, `footer`, `edits_only`, `avoid_whole_replace` (above), `read_gap` (the seconds between the two exports of a read, 2 to 60) and `tick`, which only a file of rules 2 reads (above); a flag of the run comes first, then `MD2GDOC_ACCOUNT`, then the state file's own key, then this file; a line it cannot read is a warning and the default stands |
| `client_secret.json` | `<config>/<account>/` | the OAuth client from your Cloud project; never in a repository |
| `token.json` | `<config>/<account>/` | the cached token, which remembers the scope; never in a repository |
| `auto.log`, `auto.out` | `<config>/<account>/` | once a file has a schedule: one JSON line per unattended run (time, file, exit, reason, message), and what launchd caught of a run's own output |

`<config>` is `MD2GDOC_CONFIG_DIR` when set, else `%APPDATA%\md2gdoc` on Windows, else `$XDG_CONFIG_HOME/md2gdoc` or
`~/.config/md2gdoc`. `<account>` is `--account`, else `MD2GDOC_ACCOUNT`, else `default`; a second profile is how one
machine syncs under two Google accounts or two scopes.

Environment variables: `MD2GDOC_CONFIG_DIR`, the config directory; `MD2GDOC_ACCOUNT`, the default profile.

## Layout

- [md2gdoc.py](md2gdoc.py) - the main tool (this is really all you need)
- [pyproject.toml](pyproject.toml) - install plumbing for `uv tool install`; nothing imports it
- [PRIVACY.md](PRIVACY.md) - privacy policy; the link the OAuth consent screen points at
- [AGENTS.md](AGENTS.md) - how an AI agent changes this repository: the QA gate before a commit
- [chadkit/](chadkit/) - project mgmt from [chadkit.com](https://chadkit.com)
	- [tasks.md](chadkit/tasks.md) - for the `PT-NNN` task list.
	- [language.md](chadkit/language.md) - for defining terms used in this repo.
- [docs/](docs/)
	- [concepts.md](docs/concepts.md) - what to understand before the first sync: the two ways md2gdoc writes a gdoc, and
	  refused edits
	- [features.md](docs/features.md) - every known feature and its status (planned, built, not possible, etc)
	- [examples.md](docs/examples.md) - common markdown features, synced to a Google Doc made public at the release
	- [limits.md](docs/limits.md) - which md edits are refused, and the similar edits that work
	- [design.md](docs/design.md) - how the script works: API calls, normalizer, merge, push guard
	- [similar.md](docs/similar.md) - what else does this, platform paths and tools on GitHub
	- [setup.md](docs/setup.md) - one-time Google Cloud and OAuth setup
	- [agents.md](docs/agents.md) - `--json` fields, hook recipes for AI agents, unattended runs
- [tests/](tests/)
	- [fixtures/](tests/fixtures/) - round-trip fixtures through Google's converter; the normalizer's test cases
	- [roundtrip/](tests/roundtrip/) - the round-trip record: what Google Docs and md2gdoc did with each case, live
- [scripts/](scripts/) - repo maintenance

## Release

The version is `__version__` in [md2gdoc.py](md2gdoc.py), which [pyproject.toml](pyproject.toml) reads; `--version`
prints it, with the commit and its date when run from md2gdoc's git checkout. Pre-1.0: a minor bump for a changed
command, option, state file or footer, a patch for a fix.

1. The work landed on `dev_tasks`, gated, tests and [scripts/gate-checks.sh](scripts/gate-checks.sh) green, and
   GitHub's tests ([.github/workflows/tests.yml](.github/workflows/tests.yml)) green on the pushed task branch.
2. Set `__version__`; `chadkit log add --type t_release --version X.Y.Z --summary "..." --related PT-...` as the
   release note; commit as `Release X.Y.Z`.
3. Once that commit is on `main`, the maintainer tags it and pushes the tag: `git tag -a vX.Y.Z -m "md2gdoc X.Y.Z"`,
   `git push origin vX.Y.Z`. Then `uv tool install git+https://github.com/chadn/md2gdoc@vX.Y.Z` installs that release.

## Contributing

A pull request roughly follows this repository's QA gate, the independent review every change takes before it lands;
[AGENTS.md](AGENTS.md) says how an agent runs it, and a person follows the same steps. A gate record in the pull
request is welcome and not required; the maintainer's gate at merge decides.
