# md 2 gdoc

Tool for 2-way sync between md files and google docs.

- Single python file, nothing else needed except Google Cloud config
- Designed to be used by both people and ai agents
- Features are well documented - clearly found, clearly explained, and tested.
- Supports the markdown features people use most, especially project mgmt ones like todo lists, documenting both
  the supported and the unsupported ones in [docs/features.md](docs/features.md)

## Install

One file, [md2gdoc.py](md2gdoc.py), for Windows, macOS and Linux with Python 3.11 or later. Pick one way:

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
md2gdoc --help             # all of this, plus the setup steps
```

On every command: `--dry-run` says what would happen and changes nothing; `--json` prints one JSON object instead
of prose, for agents and scripts ([docs/agents.md](docs/agents.md) has the fields and a Claude Code hook recipe);
`--account NAME` picks the profile; `--scope drive.file` (the default) or `--scope drive` chooses the Google scope at
a profile's first login. `init` also takes `--name` (the Doc's title) and `--folder` (a Drive folder id); `pull`
takes `--force`.

Every synced file and its Doc end with a footer: the paragraph `Read-only Footer For Sync`, then a `*` bullet list
of three items, `md2gdoc sync last change: 2026-10-30 09:43am PDT` (the machine's clock and zone), the file's path from
the repository root in backticks (the path as given when no repository holds it), and the Doc's link; a search for
`md2gdoc sync` finds every synced file. Whichever command
writes a side for a change refreshes that side's footer (a renamed file's path line too), so after a change made only
in the Doc the file's time is the newer; the footer never counts as a change, and a line a tool appends after it is
kept and the footer moves back to the end. A Doc whose footer is still the three paragraphs md2gdoc wrote before
the list takes one whole replace at its next push for a change, its comments written again by you.
`--no-footer` on `init`, `pull`, `push` or `sync` turns it off for that file, which the state file remembers.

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

A sync keeps the file's own text where the Doc did not change it: the Doc's changes are carried onto the file, so an
HTML comment, which the Doc cannot hold, and the file's own line breaks and blank lines stay, except in the lines
right around a change, which take the Doc's shape; a change made in the file is carried onto the Doc the same way, and a
whole replace sends the file's text, so the Doc takes the file's shape. `pull --force` writes the Doc's text as it is.

A conflict, the same line changed differently on both sides, is written to the file between `<<<<<<< api-edited`
(the file's version) and `>>>>>>> hand-edited` (the Doc's); nothing is pushed, and `sync` and `push` exit 2 until it
is resolved.

A push edits the changed lines in place, so comments and formatting elsewhere in the Doc stay, and every heading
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
([docs/setup.md](docs/setup.md), step 2).

Exit codes: 0 done; 1 usage, setup, state file or Google error; 2 conflict; 3 refused, the other side changed since the
last sync, a suggestion is pending in the Doc, a file group's file marks changed in the Doc, or an edits-only file's
changes need the whole replace.

Files:

| File | Where | What |
|---|---|---|
| `FILE.gdoc.json` | next to `FILE` | the state file: Doc id, link, Drive version, both sides' text at the last sync, `rules` (the number of the normalizer's rules that wrote them; a state file with a lower one is normalized again when read), `footer` and `edits_only` where those options were given, and for a file group `files`, the other files; commit it, so a clone syncs the same Doc |
| `client_secret.json` | `<config>/<account>/` | the OAuth client from your Cloud project; never in a repository |
| `token.json` | `<config>/<account>/` | the cached token, which remembers the scope; never in a repository |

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
	- [features.md](docs/features.md) - every known feature and its status (planned, built, not possible, etc)
	- [design.md](docs/design.md) - how the script works: API calls, normalizer, merge, push guard
	- [similar.md](docs/similar.md) - what else does this, platform paths and tools on GitHub
	- [setup.md](docs/setup.md) - one-time Google Cloud and OAuth setup
	- [agents.md](docs/agents.md) - `--json` fields and hook recipes for AI agents
- [tests/](tests/)
	- [fixtures/](tests/fixtures/) - round-trip fixtures through Google's converter; the normalizer's test cases
- [scripts/](scripts/) - repo maintenance

## Release

The version is `__version__` in [md2gdoc.py](md2gdoc.py), which [pyproject.toml](pyproject.toml) reads; `--version`
prints it, with the commit and its date when run from md2gdoc's git checkout. Pre-1.0: a minor bump for a changed
command, option, state file or footer, a patch for a fix.

1. The work landed on `dev_tasks`, gated, tests and [scripts/gate-checks.sh](scripts/gate-checks.sh) green.
2. Set `__version__`; `chadkit log add --type t_release --version X.Y.Z --summary "..." --related PT-...` as the
   release note; commit as `Release X.Y.Z`.
3. Once that commit is on `main`, the maintainer tags it and pushes the tag: `git tag -a vX.Y.Z -m "md2gdoc X.Y.Z"`,
   `git push origin vX.Y.Z`. Then `uv tool install git+https://github.com/chadn/md2gdoc@vX.Y.Z` installs that release.

## Contributing

A pull request roughly follows this repository's QA gate, the independent review every change takes before it lands;
[AGENTS.md](AGENTS.md) says how an agent runs it, and a person follows the same steps. A gate record in the pull
request is welcome and not required; the maintainer's gate at merge decides.
