# For agents changing this repository

How an AI agent, in any agent tool, makes a change here. How an agent drives the tool itself is
[docs/agents.md](docs/agents.md).

- **Before a commit, run the gate.** [scripts/gate-checks.sh](scripts/gate-checks.sh) judges the change: the tests,
  line length, linked references, evidence citations; the checks that need the chadkit CLI or the maintainer's user-ck
  checkout print skipped, and the run's last line says so. Then an independent agent reviews the change by the QA gate
  in [chadkit/workflows/user-ck/qa-gate.md](chadkit/workflows/user-ck/qa-gate.md), with this repository's parts, which
  changes take it, the tiers' paths and the standing questions, in
  [chadkit/workflows/qa-gate.md](chadkit/workflows/qa-gate.md). A change that is all prose, or whose prose lines reach
  the light floor, takes the documentation focus,
  [chadkit/workflows/user-ck/docs-gate.md](chadkit/workflows/user-ck/docs-gate.md). Without the CLI, the brief's task
  part is the pull request's purpose and [chadkit/goals.md](chadkit/goals.md) with its standing questions.
- **The roles.** The gate's reviewer and judge are the agent definitions under [.claude/agents/](.claude/agents/),
  `qa-gate-reviewer` and `docs-gate-reviewer`. Claude Code loads them from that folder and dispatches them by name as
  subagents. Any other agent tool dispatches a role by giving an independent agent, one that has not seen the
  session's own work, the definition's text as its instructions, with the brief and the diff the definition asks for.
  Where a definition names a path of the maintainer's machine, `~/src/user-ck` or `~/.claude/agents/`, the copy in
  this tree is the text meant.
- **The copies are not edited.** The files under [chadkit/workflows/user-ck/](chadkit/workflows/user-ck/) and
  [.claude/agents/](.claude/agents/) are written by a script from their source and carry its commit in their first
  lines; the maintainer's gate fails on a hand edit. A change to the procedure goes in the pull request's description.
- **The project follows the ChadKit model**, https://chadkit.com/ver/latest/CHADKIT-MODEL.md: the tasks in
  [chadkit/tasks.md](chadkit/tasks.md), the log, the decision records under [chadkit/decisions/](chadkit/decisions/),
  and one name per concept in [chadkit/language.md](chadkit/language.md). The chadkit CLI is optional: without it,
  follow the model's text by hand and say so in the pull request.
