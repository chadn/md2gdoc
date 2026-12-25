<!-- Local copy of shared workflows (user-ck/PD-004): chadkit/workflows/roles/README.md
at user-ck@448556b6f160816bf3ea7dde6bd58dada38514fc, written by user-ck's user-claude/scripts/copy-shared-workflows.sh;
edit the source, never this copy. -->

# Roles

The index of the role files: one row per role, naming the one file Claude Code loads for it
(user-ck/PD-006). A _role_ is what an agent is doing in a session: talking to Chad, building, reviewing,
searching, writing for a reader. A role earns a row when it needs different reading or different limits from the
others. For Chad, and for a session asking which agent to dispatch or which file to change.

| Role | Does | Its role file | How the file reaches it |
| --- | --- | --- | --- |
| Main session | Talks to Chad, plans, dispatches, manages the gate, commits | [main-session.md](main-session.md), read beside the agent rules file | The session-start hook prints it from user-ck's `main` |
| Builder | Builds one task to its task brief and plan, and hands back what it changed and verified | [agents/builder.md](../agents/builder.md) | Dispatched by name; the definition omits the agent rules file and opens with the safety block |
| Documenter | Writes what a person reads: words, meaning, structure, layout | [agents/documenter.md](../agents/documenter.md) | As the builder's |
| Reviewer, judge | Verifies and validates a change | [agents/qa-gate-reviewer.md](../agents/qa-gate-reviewer.md); for prose a reader acts on, [agents/docs-gate-reviewer.md](../agents/docs-gate-reviewer.md) | Dispatched by name, with the gate brief; both keep the agent rules file |
| Searcher | Reads and reports | None | Claude Code's built-in search agent, which starts with neither the agent rules file nor a project's own and cannot edit |
| Chad's PA | Keeps how Chad decides and likes to be told; reviews what is about to reach him; advises, never decides | Not decided (user-ck/PT-050) | Not decided |

A role file has the same five headings: Does, Reads, May change, Hands back, Never. The builder's and the
documenter's carry them after their safety block; the two gate agents' definitions predate them. A role file is
the unit an experiment changes: the experiment names the file, the projects and the measure (user-ck/PT-048).

## Changing a role file

- [main-session.md](main-session.md) is at most 6,000 characters: Claude Code replaces hook output past 10,000
  with a file path, and the hook drops the file for one line naming it when its whole output would pass 9,000.
  A main session reads it from user-ck's `main`, so an edit reaches sessions at Chad's merge, with no copy by him.
- [main-session.md](main-session.md) and [agents/builder.md](../agents/builder.md) are acted on like the
  agent rules file and take its gate ([qa-gate-local.md](../qa-gate-local.md), Documentation).
- The safety block is the same text in every agent definition that has one, between its two marker comments;
  the checks script refuses a difference, and a definition that sets `omitClaudeMd` without the block.
- A follower holding a local copy of shared workflows gets this folder and the builder's and the documenter's
  definitions with its `qa-gate` copy only where its config says `roles: true` under `workflows.qa-gate.local`
  (user-ck/PT-053); the reviewers' definitions come without the key. The copy is written by
  [copy-shared-workflows.sh](../../../user-claude/scripts/copy-shared-workflows.sh).
- Each agent definition pins its language model and effort in its frontmatter, the model by full id; its
  description says "pinned below" and never names the model, so a change of model is that one line, and for the
  documentation reviewer then the Language model paragraph of [docs-gate.md](../docs-gate.md) and its line in
  [the overview](../README.md), in that order. Where a description says what a dispatch names, it gives the
  alias, `fable` or `sonnet`, never a version: a dispatch can name only an alias, which Claude Code resolves
  to the current version of that name (user-ck/PT-057).
- Chad links a new agent definition from `~/.claude/agents/` once; until then no session can dispatch it.
