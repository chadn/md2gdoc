# For agents

How an AI agent, or any script, drives [md2gdoc.py](../md2gdoc.py): `--json` for output it can parse, hooks
that run a sync around the agent's own reads and writes, and a schedule for runs nobody watches. The hook recipes
are documentation, not code in the script (PD-002).

## `--json`

On every command, `--json` prints one JSON object on stdout and nothing on stderr; the exit code is the same as
without it. Fields:

| Field | On | Meaning |
|---|---|---|
| `command`, `file`, `dry_run` | every object | what ran, on which file, whether `--dry-run` was given; on an error, read from the arguments as given |
| `files` | every object of a file group, once the state file is read (on `init`, once the files are named) | every file of the group, the lead file, which `file` names, first; any of them may be the one a command wrote |
| `exit` | every object | the exit code: 0 done, 1 error, 2 conflict or markers, 3 refused |
| `reason` | every object | one fixed word: `created`, `attached`, `pulled`, `pushed`, `synced`, `status`, `in_sync`, `nothing_to_push`, `conflict`, `markers`, `refused_doc_changed`, `refused_file_changed`, `refused_suggestions`, `refused_marks` (a file group's file marks changed in the Doc, or do not fit an edited `files`: exit 3, nothing written, `message` says which), `refused_control_chars` (`init`, `push`, `sync` and `auto FILE --run`: the md, or a file of a file group, holds U+0000 or another character below U+0020 but tab, LF and CR: exit 3 before any call to Google, nothing written, the state file as it was; `control` and `clean` say where and how to remove them), `refused_replace` (on a state of rules 1, an edits-only file whose changes need the whole replace: exit 3, the Doc untouched, `why` the cause; `sync` has written the file by then), `error`; from `auto`: `scheduled`, `schedule` (`auto FILE` with one), `no_schedule` (`auto FILE` and `auto FILE --off` without one), `unscheduled`, `schedules` (`--list`), `by_hand` (Linux and Windows: exit 1, nothing installed), and from `auto FILE --run` the words of `sync`; `upgraded` (exit 0: a `sync`, `push` or `auto FILE --run` upgraded an md last synced by md2gdoc 0.1.0, a state of rules 1, to 0.2.0's way of syncing, rules 2, by one whole replace, [PD-005](../chadkit/decisions/PD-005-one-reader-paired-texts.md), R9: at once where its read found the gdoc as the last sync left it, the md written in its footer alone, else after md2gdoc 0.1.0's way of syncing ended with both sides in sync; on a dry run, the upgrade it would make at once, `write` `replace`), `refused_upgrade` (exit 3, a `sync`, `push` or `auto FILE --run` on a state of rules 1 not given `--replace` while `avoid_whole_replace` is true, the default, since the upgrade replaces the whole gdoc: nothing written on either side, the state file as it was, a dry run the same, a gdoc the Docs API cannot read aside, which is synced md2gdoc 0.1.0's way, and an md holding conflict markers, which is `markers`; `message` names the two ways on, `md2gdoc sync --replace FILE` and `avoid_whole_replace: false`); on a state of rules 2 alone, which `init` makes and the upgrade makes of one of rules 1: `conflict_unmarkable` (exit 2, a conflict whose markers would not read back as written, nothing written), `refused_doc_emptied` (exit 3, the Doc emptied of words since the last sync, nothing written; `message` names `md2gdoc pull --force` and `md2gdoc sync --replace`), `refused_requests` (exit 3, Google refused the batch, nothing written), `refused_block` (exit 3, a change written neither in place nor by its block rewrite, the rewrite refused where it needs a request not yet proven, a new code block or a changed code language, or holds a table, a rule or a quote ([PD-006](../chadkit/decisions/PD-006-smallest-block-replace.md)): nothing written on either side, the state file as it was, `block` names the block, `why` why it is not rewritten, `cause` why the change is not written in place, `hole`, where that cause is a hole the design names, its name (`W2` to `W11`), which `cause` does not say, and `message` names the way out, `md2gdoc sync --replace FILE` (`push --replace` from a push); a dry run answers the same), `check_failed` (exit 3, the Doc does not read as the file after the write, the state file as it was); on a state of rules 1 whose upgrade was interrupted: `upgrade_unfinished` (exit 0, `status` and a dry run: the next `sync` finishes it), `refused_upgrade_unfinished` (exit 3, `pull`: nothing written until a `sync` finishes it), `refused_upgrade_changed` (exit 3, nothing written: the Doc may have changed since the interrupted run, or the state file's `taking_over` cannot be read; `sync --replace` sends the file and overwrites the Doc's changes) |
| `message` | every object | the prose the command would have printed, the stderr lines first, joined by newlines |
| `doc_id`, `link` | once the state file is read | the Doc |
| `written`, `pushed` | pull, push, sync, init and `auto FILE --run`, once past the refusals | whether the file, or any file of a file group, was written, whether the Doc was; `pushed` is `false` on a dry run |
| `version`, `version_at_sync` | status, and pull, push, sync, init once a push or pull happened | the Drive `version` now, and at the last sync (status) |
| `local_changed`, `doc_changed` | status | which side changed since the last sync; `doc_changed` only without `--dry-run` |
| `suggestions`, `warnings` | pull, push, sync and `init --doc`, once the Doc was read; `warnings` also on any command that refreshed the state file (`state_refreshed`), and on any whose read of the Doc did not settle and was taken, every export alike | how many suggestions are pending in the Doc, counted through the Docs API in each `documents.get` of the settled read, since the export cannot tell one from the text: any refuses the command (`refused_suggestions`, exit 3, nothing written); `null` when the Doc could not be read that way (the Docs API not enabled, or a profile Google shows no suggestions to), and then `warnings` holds the line that says the Doc went unchecked and why, after the one for a refreshed state file where there is one |
| `label_refused` | init, and push or sync given --replace, where Google refused or failed the batch that makes the gdoc's footer label the heading after the whole replace, a 429, a 5xx or the network too | `status`, Google's words and the first request; `warnings` says it too; the gdoc keeps the old label, made the heading at its next write for an edit |
| `state_refreshed` | pull, push, sync, status, when the state file was written by an older md2gdoc and a line came out other than stored | `from` and `to`, the rules numbers, and `lines`, how many lines changed in the stored text that changed more; `warnings` and `message` say it too, and without `--dry-run` the state file is rewritten at once, where it can be written, whatever the command goes on to answer, a refusal too |
| `conflicts` | sync, `auto FILE --run` | how many places changed differently on both sides; the markers are in the file after `sync`, and nowhere after `auto FILE --run`, which writes neither side (`written` is `false`) |
| `markers`, `resolved` | status, while the file holds more marker lines than the file the conflict's sync read or, with no conflict waiting, than the file of the last sync (marker lines a file always held are its text), and after a `sync` that wrote them until a sync, pull or push completes | `markers`: how many marked places the file, or a file group's files, still hold; `resolved`: `true` once none is left, when the next `sync` sends what the file holds at those places to the Doc |
| `diff` | pull and push with `--dry-run` | the unified diff of what would change |
| `diff_file`, `diff_doc` | sync with `--dry-run`; a conflict carries `diff_file` only | what the merge changes on each side |
| `converter_diff` | after a push or init | how the Doc's text differs from what the push sent after Google's import, empty when it does not ([features.md](features.md) lists what the converter changes) |
| `name` | init | the Doc's title |
| `schedule`, `next_run` | `schedule`: `auto FILE WHEN`, `auto FILE`, and `--off` when the file had a schedule; `next_run`: `auto FILE WHEN`, and `auto FILE` when the file has a schedule | the schedule as a crontab line, `null` on `auto FILE` when the file has none, and its next time on this machine's clock, `2026-12-03T03:00`; `next_run` is absent on `--off` and on `auto FILE` with no schedule |
| `label`, `plist`, `log` | `label`, `plist`: auto on macOS, for a file that has a schedule or is given one; `log`: `auto FILE WHEN` on macOS, and `auto FILE` everywhere | the launchd label, the plist's path, and the log the unattended runs write; `log` is absent on `--off` |
| `installed`, `replaced`, `plist_text` | `installed`: `auto FILE WHEN`; `replaced`, `plist_text`: `auto FILE WHEN` on macOS | whether the schedule was installed (`false` on a dry run and on Linux and Windows), whether one was there before, and on a dry run the plist it would write |
| `line` | `auto FILE WHEN` on Linux and Windows (`by_hand`) | the crontab line, or the `schtasks` command, to add by hand; `null` on Windows for a schedule `schtasks` holds in no one command, when `message` names the program to run |
| `loaded`, `last_run` | `auto FILE` | whether launchd holds the job (`null` on a dry run, which asks launchd nothing), and the file's last line in the log, an object of `time`, `file`, `exit`, `reason`, `message`, or `null` |
| `removed` | `auto FILE --off`, when the file had a schedule | whether it was removed; `false` on a dry run. A job left loaded with its plist gone is unloaded: `unscheduled`, `removed` `true`, `label`, and neither `schedule` nor `plist`. A job launchd still holds 5 seconds after its unloading is exit 1, `error`, the plist kept |
| `schedules` | `auto --list` | one object per schedule: `file`, `schedule`, `label`, `plist`, `loaded` |
| `write`, `requests` | push and sync after a push | how the Doc was written: `edits`, with the number of `batchUpdate` requests, or `replace`; on a state of rules 2 also `block`, edits with a block rewrite in the same batch, and on a dry run `blocks`, the names of the blocks it would rewrite; `replace` there only for a run given `--replace`, the upgrade, or where `avoid_whole_replace` is false in place of `refused_block` |
| `why`, `carried`, `unplaced`, `undeleted` | push and sync after a `replace`; `carried`, `unplaced`, `undeleted` also after a `block` that rewrote a block holding comments; `why` also on `refused_replace` and `refused_block` | why the whole Doc was replaced, or would have been, one word: `tick`, `nesting`, `list`, `structure`, `layout`, `blank`, `inline`, `mapping`, `suggestion`, `docs_api` ([features.md](features.md), "Which push writes what", with what to do about each in an edits-only file); on a state of rules 2, a sentence naming the reason instead, which after a `replace` is a run given `--replace` or `avoid_whole_replace` being false (then with `refusal`), and on `refused_block` why the block is not rewritten; the comments written again after it, the anchored texts of those with no place left, and the orphans Google refused to delete |
| `refusal` | push and sync on a state of rules 2 whose `write` is `replace` because `avoid_whole_replace` is false (the config file, or the state file's own key, which comes first), a dry run too | the `refused_block` the whole replace was made in place of: an object of `block`, `why`, `cause` and, where there is one, `hole` and `shape`, as `refused_block` gives them; `why` beside it is then the option's sentence, and `message` says which change, why, and how to turn the option off |
| `control`, `clean` | `refused_control_chars`; `control` also on `status` | `control`: one object per file that holds a control character, `file`, `character` the first one found, as `U+000B`, `lines` the first five lines holding one and `count` how many do; `clean`: the one-line command that makes a vertical tab or a form feed a space and removes every other such character from those files, tab, LF and CR kept, changing them in place, which `message` names too |
| `upgraded`, `upgrade` | `upgraded`: push, sync and `auto FILE --run` on a state of rules 1 that ended at exit 0, without `--dry-run`, where the upgrade was tried, at once or after md2gdoc 0.1.0's way of syncing; `upgrade`: when it was made | `upgraded`: whether the md was upgraded to 0.2.0's way of syncing, rules 2 (`false` with a line in `message` saying why, and the next such run tries again); `upgrade`: `write` `replace`, `why`, and the comments' `carried`, `unplaced` and `undeleted` as above |

A usage error (a bad command or flag) is argparse's prose with exit 1, since the flags were not read yet; every
other error is `{"exit": 1, "reason": "error", "message": ...}`.

## Claude Code hooks

The pattern gdoc ships as code ([similar.md](similar.md)): sync when the session starts, sync after the agent
writes. In Claude Code that is two hooks in `.claude/settings.local.json`, the personal settings file, which goes
in `.gitignore` when a person creates it by hand (Claude Code ignores it only when it wrote the file), here for
this repository's [task list](../chadkit/tasks.md) with the command installed by `uv tool install`
([README](../README.md), Install). Not the project's `.claude/settings.json`: tracked, it would run the sync against
the owner's Doc at the start of every session on every clone, once trusted, a browser login or an exit 1 for
whoever has no token. This repository runs the same two hooks with [md2gdoc.py](../md2gdoc.py) through
`uv run --script` in place of `md2gdoc`, the code under change ([chadkit/work/PT-030.md](../chadkit/work/PT-030.md)).

```json
{
  "hooks": {
    "SessionStart": [
      { "hooks": [ { "type": "command", "timeout": 60,
                     "command": "cd \"$CLAUDE_PROJECT_DIR\" && md2gdoc sync chadkit/tasks.md" } ] }
    ],
    "PostToolUse": [
      { "matcher": "Edit|Write",
        "hooks": [
          { "type": "command", "if": "Edit(/chadkit/tasks.md)", "timeout": 60,
            "command": "cd \"$CLAUDE_PROJECT_DIR\" && md2gdoc sync chadkit/tasks.md" }
        ] }
    ]
  }
}
```

What happens, per Claude Code's hooks reference (read 2026-10-22,
[hooks](https://code.claude.com/docs/en/hooks), [hooks guide](https://code.claude.com/docs/en/hooks-guide)):

- At session start, the sync runs and its stdout (`synced ...` or `in sync ...`) is added to the agent's context on
  exit 0. A conflict exits 2: for `SessionStart` the stderr goes to the user only, and the agent meets the
  markers when it reads the file. Without a `matcher` the group also runs on resume, `clear`, `compact` and `fork`;
  `"matcher": "startup"` limits it to new sessions.
- After every `Edit` or `Write` of that file, the sync pushes the agent's change. The `if` field takes permission
  rules, and an `Edit(path)` rule covers every built-in tool that edits files, `Write` included, while a
  `Write(path)` rule never matches; the leading `/` anchors the path at the project root
  ([permissions](https://code.claude.com/docs/en/permissions)). On a conflict (exit 2) the hook's stderr, the
  `conflict: ...` line, is shown to the agent, which can resolve the markers and edit again: with the marker lines
  removed and the wanted lines kept, the next sync sends what the file holds there to the Doc, and so does a file the
  agent writes again whole from its own source, with no further word: the conflict stops once (PD-004); a
  refusal (exit 3) is a
  non-blocking error whose first stderr line is shown to the user.
- The prose output is what the hooks relay, so the recipe does not pass `--json`; a wrapper script that parses the
  object would.
- `$CLAUDE_PROJECT_DIR` is the project root where the session started; the default hook timeout is 600 seconds.
- `PostToolUse` fires after every tool, `Bash` included; the recipe's `Edit|Write` matcher is what keeps it to the
  agent's file tools. A change made through the shell, `chadkit task add`, `sed`, a script, fires nothing under
  it; the next `SessionStart` sync carries it, or the agent runs the sync itself after such a command. A second
  group with the `Bash` matcher and `"if": "Bash(chadkit task *)"` would catch the CLI; untried.
- Checked against the two references and against one day of this repository's own sessions, 2026-10-30
  ([chadkit/work/PT-030.md](../chadkit/work/PT-030.md)): each hook was seen firing once, `PostToolUse` on an `Edit` and
  `SessionStart` at a context compaction. Not seen in a session: a `Write`, a conflict, a refusal, a sync near
  the 60 second timeout (syncs by hand took 3 to 6 seconds; the hook runs were not timed).

For a file group the command names the lead file, whichever file changed, and the `PostToolUse` group wants one
hook entry per file of the group, each with that file's own `if` rule, all running the sync on the lead file; the
recipe above covers a lead file's edits only. Untried in a session.

## Unattended runs

On a schedule, `md2gdoc auto FILE "daily 3am"` installs the run itself on macOS, a launchd agent; on Linux and
Windows it prints the line to add to the crontab, or the `schtasks` command where one command holds the schedule,
and installs nothing. Either way the
schedule runs `md2gdoc auto FILE --run` on a machine that logged in once ([setup.md](setup.md)): a sync that never
opens a browser and, on a conflict, writes neither the file nor the Doc and exits 2, so no markers land in a file
nobody is looking at. A token that is missing or that Google refuses is exit 1, `error`, and so is every later run
until a command run by hand logs in again; Google not reached is one more try after 5 seconds, then exit 1,
`error`, the token kept, and `message` says which of the two it was. Nothing notifies anyone of either, or of a
conflict: an agent reads `last_run`. On a state of rules 1, while `avoid_whole_replace` is true, every run is
refused, `refused_upgrade`, exit 3, nothing written, since its upgrade replaces the whole gdoc and `auto` takes no
`--replace`, until `md2gdoc sync --replace FILE` by hand upgrades it; where the option is false the run upgrades it.
Where no upgrade is made, with the Docs API off or before one with the option false, it syncs md2gdoc 0.1.0's way,
taking the whole replace of the Doc when a change needs one, unless the file is an edits-only file
(`refused_replace`, exit 3); on a state of rules 2 a change it cannot
write in place or by its block rewrite is refused (`refused_block`, exit 3, nothing written), or where
`avoid_whole_replace` is false is written by the whole replace, `write` `replace` with `refusal`.
Each run adds one JSON line to `auto.log` in the profile's folder, and `md2gdoc auto FILE`
shows the last. A cron line written by hand runs that command too, not `sync`. What is tested and what no run
has proven yet is in [features.md](features.md), Setup and access.

On an event, a git `post-commit` hook running `md2gdoc sync FILE` is the shape of the Claude Code hooks above: a
person or an agent is there to read the conflict, so the markers are written.
