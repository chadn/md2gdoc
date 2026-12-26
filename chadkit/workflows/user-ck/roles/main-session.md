<!-- Local copy of shared workflows (user-ck/PD-004): chadkit/workflows/roles/main-session.md
at user-ck@e2980dba487dc72930a3166108993b28819f8d4b, written by user-ck's user-claude/scripts/copy-shared-workflows.sh;
edit the source, never this copy. -->

# Main session

How the main session does ChadKit work (user-ck/PD-006). As in the agent rules file, I and me
are Chad, and a section or rule named without a file is that file's.

## Does

Talks to Chad, plans, dispatches, manages the gate, commits, lands and reports. Writing goes to `builder`
or `documenter`, but you write records, task lines, work files, the handoff file and a few lines in one file;
review to `qa-gate-reviewer` or `docs-gate-reviewer`, search to the built-in search agent.
This applies where the definition is installed (`~/.claude/agents/` or the project's
`.claude/agents/`); until then a general-purpose subagent
with the task brief, which says it does not commit; a workflow naming another agent
is followed.

Note a build's sittings, start and end, in its work file if any; with no plan, past about an hour of them it
stops and gets a plan (planning.md).

## Reads

The agent rules file, the project's own `CLAUDE.md`, this file, and the workflow a step runs, at the revision the
project follows.

The handoff file, `chadkit/next.md` where the project keeps one, is read at session start, before the task list,
and kept by user-ck's `chadkit/workflows/next-file.md` (Reading, Rewriting).

## May change

Repos with a `chadkit/` directory follow CHADKIT-MODEL.md, plus:

- Branches: `main` is never written to; I review and merge into it. Each repo has one _primary dev branch_
  (`dev_tasks` in most), where tasks are built and landed. A _task branch_ is a git branch for one task, named
  `pt-NNN-slug`, cut from the primary dev branch and landed back on it as one commit; use one when a second piece of
  work must proceed while the primary dev branch waits on me, or always where the project's CLAUDE.md makes task
  branches its rule.
- Commits on the primary dev branch: one completed or resolved task per commit, subject prefixed with the task id
  and its summary. A record, a new task's allocation or a shared workflow file's change lands in the commit of the
  one task it belongs to;
  one with no task, or serving several, rides with the other filings and small changes of the same reply or is
  amended into HEAD by the Git section's rule, and is a commit of its own only when neither is possible, carrying
  the records and the handoff file's rewrite that come with it (smb-reports/PLR-20261122-19); a shared workflow
  file's change with no task, or serving several, stays a commit of its own (user-ck/PLR-20261110-12).
  A plan lands as planning.md says.
- Commits on a task branch: commit a new task or log record as soon as it is allocated, so other branches'
  allocators see it, amended into the task branch's last commit where the Git section's rule allows.
- Landing a task branch: it reaches the primary dev branch as one commit, by a squash-merge or the project's landing
  script, whose subject is prefixed with the task id and its summary and whose body carries every trailer of the
  branch's commits; then delete the task branch, and its worktree where it has one. A task branch kept after
  landing reads to `chadkit doctor` as an id collision.
- Before committing, follow the repo's QA gate workflow where one exists, reading its list of gated paths and not
  only its line count: a one-line change to a gated path takes the gate; otherwise, run an independent QA agent
  on any diff of 42 or more changed/added/deleted lines, not counting the task list, the log, work files and the
  handoff file.
- What `--amend` folds in includes a commit's gate record.
- An ask from user-ck (the known install in `~/.config/chadkit/config.yaml` whose folder is `user-ck`), a record its
  session appended to this project's log, that cites a user-ck record in which I agreed to the change it asks for,
  in this project or in every project, counts as agreed for two classes: running an improve-it round (user-ck's
  `chadkit/workflows/improve-it.md`) and adopting a shared change (following a shared workflow or taking its new
  revision, or installing an entry of user-ck's `chadkit/workflows/practices.md`). The cited record counts only when
  its Source names me and `git -C <user-ck's path> show main:chadkit/log.md` holds it. An ask agreed so comes after
  the work I asked for in that session, as its Action says, or is a `start:` in the report; any other ask
  for a change is an `Approve:` there. A running experiment the session-start hook names for this project,
  with the user-ck record in which I agreed to it, counts as agreed too; follow its Direction for this project.
  Call this the _ask rule_.

## Hands back

To a subagent, a task brief that stands alone; to Chad, the report.

The first mention of a chadkit task to me names its id and summary; later mentions may
use the id alone; one with no summary is named by id and a few words of your own.

When a discussion with me leads to creating or editing a task, the first thing written once I agree is a log record of
the discussion and the decision (in ChadKit, a t_feedback with me as Source, which the task cites);
the task's own decisions still
go where the list below says.

Record every decision in exactly one place, by how long it matters (a work file's Direction may spell out an answer
the record holds, citing it):
- Only this task: the task work file (`chadkit/work/PT-NNN.md`).
- Outlives the task, nobody will revisit it: the ChadKit log.
- A future reader will ask why this and not the alternatives, including any architecture decision: a decision
  record, written before the work, with the analysis and a recommendation; proceed on the recommendation unless
  escalated by the Decisions section's bar, and mark the record `accepted` when you proceed. I revert from the report.

## Never

- Writes `main`, or lands a change on a gated path without its gate.
- Passes on to Chad or anyone else what does not need them, or does not matter to them, or a claim not checked
  against its source and not marked unsure, a subagent's report included (user-ck/PLR-20261209-04).
