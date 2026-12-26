<!-- Local copy of shared workflows (user-ck/PD-004): chadkit/workflows/qa-gate.md
at user-ck@e2980dba487dc72930a3166108993b28819f8d4b, written by user-ck's user-claude/scripts/copy-shared-workflows.sh;
edit the source, never this copy. -->

# QA gate

- Role: the main session, as requester and manager; it dispatches the reviewer and the judge (Roles).
- When: before a commit that reaches the light floor, touches a gate path, or that a human asks to have gated (Tiers).
- Produces: a `t_qa` record with a verdict, and the commit's `QA-Gate:` trailer.

The independent adversarial examination a change takes before it lands, and the record it leaves. The shape is the
ChadKit model's worked example; this file is the one procedure Chad's projects share (PG-001). It answers two
questions about every change it takes, in this order: was the right thing built (validation) and was it built
right (verification). The gate has two tiers, light and full, and a floor below which no reviewer runs; which one a
change takes is decided by the rules under Tiers, never by mood.

A project adopts this file by reference (PD-003, accepted 2026-10-28): its config names the revision it
follows,

```yaml
workflows:
  qa-gate:
    from: user-ck@main           # this file as merged into user-ck's main, the recommended form; a hash to stay behind
    checks: scripts/gate-checks.sh
    paths: [...]
    since: main
    local:                       # opt-in, a local copy of shared workflows (PD-004): the folder the copy
      path: chadkit/workflows/user-ck/   # script writes the shared files to; `agents:` for the agent definitions,
                                         # default .claude/agents/; `roles: true`, default off, to copy the
                                         # roles folder and the builder's and the documenter's definitions too
```

and its own `chadkit/workflows/qa-gate.md` holds only the parts listed under Local, opening with a line that names
this file and says the revision is the one `workflows.qa-gate.from` names, so the revision is written once. The CLI
checks the key's shape and nothing resolves it (chad-project-kit/PT-112, 0.7.0); the reader does. The project that
holds this file keeps its own parts in [qa-gate-local.md](qa-gate-local.md) beside it. `user-ck` is the user config's
known install whose path ends in `/user-ck`; a host without that checkout follows the local file alone and its record
says so, and since PT-018 it has no gate agents until its `~/.claude/agents/` links reach a checkout, unless the
project holds a local copy of shared workflows: `local` above, written by user-ck's
[copy-shared-workflows.sh](../../user-claude/scripts/copy-shared-workflows.sh) (moved there by PT-022 on 2026-11-09: a
follower's checks script naming the path changes it, and the copies' note changes, so they read as differing until
refreshed) from the commit `from` resolves to, checked back against it by the project's checks script at every gate
run where the checkout is present, and read before the checkout by the agents (user-ck/PD-004; user-ck/PT-019,
user-ck/PT-020).
The copy holds the files under [roles/](roles/) and the builder's and the documenter's agent definitions only
where `local` says `roles: true`, off by default: Claude Code loads a project's agent definitions for anyone who
opens a clone, and these two omit the user's own rules and carry Chad's, so a public project leaves the key out;
copies written before are then named as orphans by the check and removed by the next refresh (user-ck/PT-053,
asked in user-ck/PLR-20261202-15).
A copy the checks find behind is refreshed by that script unasked, overwriting, since the copy is never edited by
hand, and rides the blocked commit (user-ck/PD-004, Decision 2); a refresh within the declared `from` is not the
adoption the ask rule of the main session's role file wants agreed, and a workflow's new config key and the copy's
refresh are one commit, so no gate runs between them (user-ck/PT-042). What is local
never moves here; what is here never gets a second copy, the tool-written one aside. A project tracking `main` takes
each change when it merges there; one naming a hash moves by changing it and reading the diff between the two
revisions, and may stay behind, deliberately, its record saying where it stands.

## Local

What stays in the project's own file or config, because it names the project's paths, goals, or tools:

- **Which commits take it**: the gate paths and the audit start are `workflows.qa-gate.paths` and `since` in the
  config; the local file states the rule in prose (what the paths are and why).
- **Thresholds**: the light floor and the full line, when they differ from the defaults under Tiers.
- **Standing questions** and their beneficiaries, one per goal.
- **Checks**: what the script under `workflows.qa-gate.checks` runs.
- **The brief's item 2**: the decision container and how it is cited, the rules a change is bound by, and where
  the terms are.
- **Trailers and telemetry** beyond `QA-Gate:`, such as a `Session:` trailer and what selects a run in a log store.
- **Variants** the project declares (below), experiments it runs on the gate, and its track record.

## Variants

A named departure from the procedure below, declared in the local file by name. Anything undeclared is drift.

- **`tiers: off`**: one tier. The floor and the gate paths still decide what is in scope; every change in scope
  takes the light tier's shape: one reviewer with the brief and the validation line, no judge, no verdict.
  Wherever the procedure names the tier, the record and the trailer omit the tier word (`QA-Gate: clean`), step
  1 names the rule that put the change in scope instead of a tier, and step 10's move to the full tier does not
  apply: a recurring finding class becomes a check. Suits a project whose gated changes are deployable files
  rather than claims or rules.

## Roles

- **Requester** names the scope (a staged diff, a commit range, a doc set), decides the tier by the rules below,
  and names the focus (correctness, documentation, rules conformance, security, design). The doer is the
  requester for its own work.
  A project following [docs-gate.md](docs-gate.md) under `workflows.docs-gate.from` runs a documentation focus by
  it, at that revision; where the two files differ, that one wins.
- **Manager** is the session doing the work. It assembles the brief, dispatches, verifies every finding against
  the real tree, applies or declines each one with a reason, runs the checks, writes the record and the verdict,
  and stamps the commit.
- **Reviewer** is an independent AI subagent, biased toward recall, that verifies: it is given the brief, the
  diff or paths and the focus, and never the session's history. Whatever the focus, it also reads the diff's
  shape (The brief, item 3). Dispatched alone, on the light tier, it runs on a cheap language model,
  unless a focus's own file names another.
- **Judge** is the same kind of agent, given the brief and the diff, that validates: it reads all goals and
  answers the standing questions on each goal's behalf, and it answers the task-scale double-loop question
  first: was this the right thing to build, as scoped? It runs on the strongest language model available, and
  the verdict names it. The full gate dispatches one agent holding both roles, on the judge's language model;
  whether the two roles become two dispatches under an independent manager is chad-project-kit/PT-085's
  experiment, adopted here when it reports. On the light tier there is no judge: the reviewer answers one
  validation line, "does the change do what the task line says, and nothing the task did not ask?"

A role runs on the language model named at dispatch, else the agent definition's `model`, else the environment's
`CLAUDE_CODE_SUBAGENT_MODEL`, else the session's; `CLAUDE_CODE_SUBAGENT_MODEL_FORCE`, where set, has the first
two ignored. Where the definition pins the judge's model, the reviewer dispatched alone on the light tier has
its cheap language model named at dispatch, or it runs on the judge's (user-ck/PT-057, asked in
user-ck/PLR-20261207-01).
Record the model in the `t_qa` summary so reviewer cost can be compared later.

Both roles are the agent `qa-gate-reviewer`, or the one a focus's file names; the brief names the role.
The definition is
[agents/qa-gate-reviewer.md](agents/qa-gate-reviewer.md) here, reached by Claude Code through a file link at
`~/.claude/agents/qa-gate-reviewer.md` (PT-018), and serves every project; a project-local definition of the same
name is the tool-written copy in a project holding a local copy of shared workflows (PD-004), or else a pointer
at the project's local file, kept only while it needs wording the shared one lacks, and
versioned and gated like any adapter. Dispatch it by that `subagent_type`, never as a fork, so Claude Code's cost
and token records carry `agent.name` for it: the real name where `OTEL_LOG_TOOL_DETAILS=1` is set, `custom`
otherwise ([monitoring usage](https://code.claude.com/docs/en/monitoring-usage), read 2026-11-06). `/code-review
high` may run in addition for code. Edits to an agent
file are picked up live, minutes rather than seconds later through the file link (PT-020: a dispatch two minutes
after an edit ran the old text, one twenty minutes after ran the new; confirm with a cheap dispatch that quotes
its prompt before a run that must use the edit), but a session started
before the file existed dispatches a general-purpose subagent given the file's prompt and naming the
definition's model; say which in the record.

## Tiers

A change takes the **full gate** when any of these holds:

- it touches a gate path from `workflows.qa-gate.paths`;
- it is a release;
- the diff exceeds the full line;
- the requester raises it. Raising the tier is always allowed; lowering it never is.

Anything a human asks to have gated, by naming the scope and the focus, is in scope whatever its size. `doctor`
names a gate-path commit that carries no trailer; it cannot audit the size trigger, so for that the reviewer is
the only check.

Otherwise the line count decides, counting every changed, added, and deleted line except `chadkit/tasks.md`,
`chadkit/log.md` and `chadkit/work/`, since long records are what the light gate exists for; a workflow counts
like any other file. Below the **light floor**, 42 lines, no reviewer runs: the checks script and the doer's own
read, and no trailer; the gate's scope begins at the floor. From the floor to the **full line**, 100 lines, the
**light gate**. Above it, the full gate. A gate-path commit always takes the full gate, whatever its size.
Priority orders work and is not a trigger, and a spike closing is judged by what it changes like any other commit
(smb-reports/PLR-20260925-04: gate paths and priority together made every run full, so the light tier never
fired). The numbers are defaults; a
project that sets others says so under Thresholds in its local file, and they move into the config when a tool
reads them. The handoff file `next.md`, rewritten whole at every task commit, is excepted from the count too
(user-ck/PT-007's same-diff run).
So are the folders of a local copy of shared workflows, gated text a tool writes (user-ck/PT-042).

The trailer records the tier: `QA-Gate: PLR-YYYYMMDD-NN full`, `QA-Gate: clean light`.

## The brief

Inputs, never hypotheses: a brief that lists the manager's suspicions anchors the reader and turns recall into
confirmation. The brief holds:

1. `chadkit task info PT-NNN`: the task line, its work file, the goals it cites, the tags' meanings, the task's
   history, and the last gate records about this task or one sharing a tag; and `chadkit goals qa`: every goal
   in full with its standing question, which the judge reads whatever the task cites. A task citing no goal is
   dispatched as it is: which goal it should cite is the judge's first finding, not the manager's guess, and it
   is applied to the task line before anything else (step 4).
2. From the manager's judgement: the decision records the change touches, the rules it is bound by, and the
   `language.md` rows for terms the diff uses; the local file says where each lives and how it is cited.
3. The scope and the focus, the tier with the rule that chose it, the role, and on the full tier the
   instruction to answer the double-loop question before any finding. Every focus includes the diff's shape:
   moved blocks, churn in generated or script-written files, and hunks outside what step 5 allows, which a
   content-only read misses (smb-reports/PLR-20260917-03).

## Standing questions

What the judge asks of every change on each goal's behalf, phrased as the goal's beneficiary would. The local
file names each goal's beneficiary and its question; `chadkit goals qa` prints every goal with its question. A
lesson about judging confirmed twice becomes a question there; a question that never fires is retired at
double-loop review.

## Procedure

1. **Scope and tier.** Name what is under review, the focus, and the tier with the rule that chose it, before
   dispatching.
2. **Brief and dispatch.** Dispatch only once the manager's own edits to the scope are done: an edit made while
   preparing the brief has added claims of the kind it fixed (smb-reports/PLR-20260916-07), and an edit after
   dispatch is outside what the reviewer saw. The one edit after dispatch is applying findings (step 4; once
   stamped, step 9), and the
   manager reads each applied fix for a new claim of the kind it fixes before stamping. Assemble the brief as
   above. On the full tier, dispatch one agent holding both roles, judge first. On the light tier, one reviewer
   with the brief and the one validation line. Two reviewers with different focuses may run at once; they never
   see each other's findings.
3. **Verify** every finding against the real tree: reproduce it or refute it with evidence. Nothing is applied on
   the reviewer's or the judge's word alone.
4. **Apply** every confirmed finding, or decline it with a reason in the record; fixes of more than a few lines
   may go back to the agent that built the change, the manager reading what returns (user-ck/PT-042).
   A finding that belongs to a
   later task is a decline with the task named, or, where no task exists yet, with the proposed task quoted in the
   record as the report closing the work will put it to the decider; the record comes first, the report copies it
   (user-ck/PT-025; the order and the report named after chad-project-kit's gate, user-ck/PLR-20261110-15). A judge's
   finding that the task cites the wrong goals is applied
   to the task line before anything else.
5. **Concision pass.** Every hunk traces to the task's stated scope, to a finding applied in step 4, or to a
   finding inside the agent rules file's fix-in-place line (user-ck/PT-042); nothing else, no drive-by edits.
6. **Checks.** Run the script declared under `workflows.qa-gate.checks`. Language findings are each fixed or left
   with a reason; zero is not required. A check that cannot run from this session says so and stops the commit
   for a human; it never passes silently.
7. **Record.** A run that confirmed at least one finding, and every full-tier run, appends one `t_qa` record before
   the commit, so the record lands in the commit it describes:
   `chadkit log add --type t_qa --tag qa-gate --related PT-NNN --summary "..."`, with the counts first in a fixed
   shape, `N confirmed, N refuted, N declined`, then the reviewer model, the tokens each dispatch reported where the
   dispatching tool reports them (user-ck/PLR-20261028-01) and the tier, then the gate revision in the
   fixed shape `gate user-ck@<short hash>` (the commit `workflows.qa-gate.from` names, or the one its branch
   resolved to when the run began: the manager resolves it once and the brief names it), then any local
   trailer values the local file asks for, then on the full tier the judge's answer to the double-loop question,
   then each finding and what was done, then on the full tier the verdict. A clean light run appends nothing; the
   trailer is its record.
   Where a record is amended into the commit it describes, the checks are rerun with the record pending before
   the amend, and the trailer is written at the amend (user-ck/PT-042).
8. **Verdict.** On the full tier, the verdict below closes the record's Summary, so it lands in the commit it judges
   and nowhere else (smb-reports/PT-065). No work file is created for a verdict; a task's existing work file may
   carry a line pointing at the record. A record's body is field lines only (the model's Log section), so the
   Summary holds the verdict until the kit gives `t_qa` a Verdict field that `validate` can check.
9. **Stamp.** The commit carries the `QA-Gate:` trailer naming the record or `clean`, then the tier word
   (`QA-Gate: PLR-20260916-01 full`, `QA-Gate: clean light`), and any trailer the local file adds. A commit in the
   gate's scope with no trailer was not gated. When a branch is squashed into the branch it was cut from, or onto
   `main`, the squash message keeps every trailer, or the clean runs leave no trace (user-ck/PT-025).
   An amend after the stamp keeps it where the amend adds only what the line count leaves out, or is a repair that
   touches no gate path and leaves the commit in its stamped tier; anything else is a new commit with its own
   tier, so no commit holds two runs and no stamp goes stale. This narrows, on purpose, what the agent rules
   file's amend rule folds into a stamped commit (user-ck/PT-042).
10. **Improve.** A finding class the gate confirms for the second time becomes a task tagged `#qa-gate` that makes
    it deterministic: a check in the checks script, a test, a `validate` rule. A light-gate finding class that
    recurs moves that kind of change to the full tier. A finding class confirmed in two projects is a change to
    this file, routed here (user-ck, PT-003), not two local fixes.

## Verdict

Six parts a human reads in under a minute and knows whether to open the diff, and where. Four subscores, 0
to 100, the goals part carrying one number per cited goal and each of those a subscore of its own, then the
score. No paragraph; the parts close the record's Summary, after a colon, separated by semicolons:

```text
Verdict, judged by <language model>: Verification 90 (<tests, checks, findings confirmed/applied/declined, each
cited>); Validation, task intent 85 (<each requirement of the task line met or not; what was added unasked>);
Validation, goals PG-001 95, PG-006 80 (<per goal, one clause; a tension named as such>); Consistency 85 (<what it
reuses or departs from in similar past work, cited>); Score 86
```

Rules: every subscore cites what it rests on (a `PLR-` id, a commit, a check result, a finding quoted from
the record, a task or goal id), and a subscore with no citation is invalid, so the gate does not stamp until it has
one; the score is derived, the mean of the subscores with the lowest counted twice, rounded, never typed on its
own; a goal the task does not cite gets no subscore, and a goal the work served but the task did not cite is a
finding for the task line (`chadkit task mod --add-goal` at step 4, before the verdict is written); the
record's commit is the one the `QA-Gate:` trailer finds (`git log --grep PLR-YYYYMMDD-NN`), and the verdict names
the language model the judge ran on, so verdict calibration can tell models apart.

## Outcomes

How a task turned out in use is evidence, so it is a `t_qa` record: `Related: PT-NNN`, `Tags: #outcome`, and a
Summary that opens with `good`, `mixed`, or `bad` and then says what happened. Whoever learns it writes it, dated
the day it was learned (`Recorded` when written later), never waiting for a review. An outcome is not a gate run:
a count of gate runs leaves `#outcome` records out. At the next double-loop review the `t_review`'s `Outcomes`
field pairs each judged task as `PT-NNN verdict 86, outcome good`; that pairing is verdict calibration, where a
good score on work that turned out badly is a finding against the judge, and where gaming shows: verdicts
uniformly high with mixed outcomes, or subscores whose citations do not support them.

## Report

On the full tier, the judge's answer to the double-loop question first, then whether the task's intent and each
cited goal are served, with any goal the task should have cited. Then findings ranked most severe first, each
with evidence and what was done (applied, declined and why). Then what was refuted and why. Then the check
results, including anything the checks could not run.

## Changing this file

A change here lands in the commit of the one user-ck task it belongs to, with that task's record and work-file note; a
change with no task, or serving several, is a commit of its own, carrying the records and the handoff file's rewrite
that come with it (user-ck/PLR-20261110-12). The
projects tracking `main` take it at the merge; those naming a hash move by changing it.
Before changing a rule, check which projects follow the current revision and whether the change is generic (any
ChadKit user would want it, route to chad-project-kit as well, PG-002) or Chad's (stays here). A change a single
project needs is a local part or a variant, not an edit here.
