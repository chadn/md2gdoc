<!-- Local copy of shared workflows (user-ck/PD-004): chadkit/workflows/planning.md
at user-ck@e2980dba487dc72930a3166108993b28819f8d4b, written by user-ck's user-claude/scripts/copy-shared-workflows.sh;
edit the source, never this copy. -->

# Planning

- Role: the main session plans; the QA gate's judge or one reviewer reads the plan (Plan review).
- When: before the build of a task that will take the full gate, that its doer expects to take more than about an
  hour, whose doer has a question or an assumption the task does not settle, or that is tagged `#bychad`, whatever
  its tier (When a task gets a plan).
- Produces: the Plan section with its Estimate, the Assumptions and Questions sections of the task's work file, and
  Direction once answered.

How a task gets a plan before it is built, and how the plan feeds the QA gate: a human confirms the right thing is
about to be built before the cost of building it, and the gate checks the build against what was planned. Read by the
session planning a task, the gate manager dispatching the plan review, and the judge or reviewer reading the plan. How
to plan well is not this file's concern; compose with a maintained planning skill (the model's Reuse skills section;
chad-project-kit/PT-007). This file owns where a plan lives, when one is required, when it waits, and when it is
reviewed (chad-project-kit/PT-073, chad-project-kit/PLR-20260928-01), and since user-ck/PLR-20261221-01 the hours
a plan estimates and when a build stops against them. Written there, shared here from 2026-10-27
(user-ck/PT-010); a follower adopts it by reference, as it adopts the gate (user-ck/PD-003):

```yaml
workflows:
  planning:
    from: user-ck@main           # this file as merged into user-ck's main, the recommended form; a hash to stay behind
```

Its local parts, listed under Local, live beside the project's local gate file: in a file of this name for a
follower, in `planning-local.md` for this project when it needs one.

## When a task gets a plan

- Every change that will take the full gate, by the rules under Tiers in the QA gate the project follows, gets a
  plan before the build. The tier is judged from the task and the plan; a change that grows past the full line
  while being built stops and gets its plan then (the doer's rule, answering question 1's why-not in
  chad-project-kit/PT-073's work file).
  The stop is for scope that grows: findings fixed inside the task, as the agent rules file's fix-in-place line
  has them, do not stop for a plan, and the tier is still judged on the final diff (user-ck/PT-042).
- A task its doer expects to take more than about an hour, counted as the Estimate is (What a plan holds), gets a
  plan before the build, whatever its tier. One built with no plan stops when it passes about an hour and gets its
  plan then; the session notes each sitting's start and end, as the main session's role file asks, so it can tell.
  New for a follower. The human agreed that every plan carries an estimate (user-ck/PLR-20261221-01); that a task
  over about an hour gets a plan to hold one is the choice of user-ck/PT-060's session (user-ck/PLR-20261222-02).
- Any other task gets a plan only when the doer has a question, or an assumption the task line and its work file
  do not settle.
- A `#bychad` task, one Chad jotted down before it was planned, always gets a plan whatever its tier, and the plan
  always waits for Chad, with or without questions. The tag's meaning is in [language.md](../language.md); a
  project that uses it says so under Local.

## What a plan holds

The plan is sections of the task's work file, `chadkit/work/PT-NNN.md`, created for it when the task has none.
It points at the task line and never restates it (chad-project-kit/PLR-20260918-01).

- **Plan**: the steps, the files and commands they touch, and the tests that will show it works.
  - **Estimate**: the line that opens the Plan section, in _active session hours_: the hours sessions spend at work
    on the task, not the clock time since it began, so nights and waits on the human are not in them. It covers the
    build and its gate, not the plan or its review, and is a guess, never a promise. Beside it the session writes
    the start and end of each _sitting_, one unbroken stretch of that work, read from the clock, since a session has
    no sense of elapsed time; the sittings added up are what the stop under Two phases is measured against.
    Every plan carries one, which is new for a follower (user-ck/PLR-20261221-01). The unit is the one
    md2gdoc/PT-066's work file counted that task in, from the transcripts with gaps over 15 minutes left out: 126
    hours, none planned (md2gdoc/PT-078's retrospective).
- **Assumptions**: what the doer takes as settled that the task line does not say.
  An assumption that pre-empts a question is a question.
- **Questions for the human**: numbered, each with lettered options, the recommended one first, and why, why
  not, side effects and reversal, the recommended one marked so, so the human can answer by reference (1a, 2b;
  user-ck/PT-025).
- **Direction**: added once the human answers, dated, with the log record that carries it; each answer spelled
  out, not only its letter.

## When it waits

- A plan holding a question: `chadkit task wait PT-NNN`, and the work stops until the human answers.
  The answers go in Direction and in a `t_feedback` record; then `chadkit task resume PT-NNN`.
- A plan holding only assumptions proceeds.
  The gate reads them, and an assumption the human would have corrected is a finding there.
- A `#bychad` plan waits whatever it holds: `chadkit task wait PT-NNN`.
- A plan that waits is answered when its work file has a Direction section written after the plan.
  Until then nothing is built, even when the work file existed before the plan, holds an older Direction, or the
  task was resumed.

## Two phases: planning, then building

- Planning: write the plan, correct the task's goals, tags, and needs with `chadkit task mod`, take the plan
  review below, then wait or proceed as above.
- Building: build to the plan and its Direction.
  At each step of the plan the session reads the clock and adds up the sittings. At about ten times the Estimate
  it stops: it writes what it now knows, then a new plan and a new Estimate for the work left in the old ones'
  place, moves the old ones to Departures, and tells the human what changed, without being asked, with three
  numbers: the first Estimate, the hours spent and the new Estimate.
  The new plan takes the plan review again and the build goes on without waiting, unless the plan holds a
  question; the sittings held against the new Estimate are those after the stop.
  A second stop on the same task waits for the human, as a plan holding a question does (When it waits).
  New for a follower. The stop, the new plan and telling the human are the human's word, and ten times is their
  cutoff, so that no plan runs a hundred times over (user-ck/PLR-20261221-01); going on after the first stop and
  waiting at the second came from the plan review of user-ck/PT-060 (user-ck/PLR-20261222-02).
  A task brief to an agent that builds carries the Estimate, the sittings so far and this stop, since that agent
  reads the work file and not this one.
  A departure from either that the doer decides goes in a **Departures** section beside the plan, each entry dated
  and with why; a departure needs no log record, which Direction alone must have; a build that followed the plan
  writes none (chad-project-kit/PT-127, chad-project-kit/PT-144).
  A fix made beyond the plan is a departure and is written there, a finding the gate applied aside, which its
  record holds; what the report says of it is the agent rules file's (user-ck/PT-042).
  A spike closes by promotion, as the `#spike` row in the project's `language.md` says; a `#bychad` spike's output
  is the new tasks it makes actionable.
  A `#bychad` task that is not a spike adds no task for scope found while building, a prerequisite it cannot finish
  without aside; the scope is proposed in the report instead, except where a workflow requires a task, such as the
  QA gate's improve step; what a finding the gate defers to work that is not yet a task quotes is the QA gate's step
  4, not this file's (user-ck/PT-025).
  Scope found is work beyond the task; a finding inside the agent rules file's fix-in-place line is not scope
  (user-ck/PT-042).

## Plan review

A plan is reviewed before the build and before any of its questions reaches the human, who should see only the
questions they are really needed for (chad-project-kit/PLR-20260928-03).

1. Dispatch:
   - a full-tier change's plan, or any plan whose Estimate is over about an hour, which is new for a follower
     (user-ck/PLR-20261221-01): the judge, as the full gate does (the QA gate's gate brief), with the plan as the
     scope and the double-loop question first: is this the right thing to build, as scoped?
   - of those, a plan whose diff is expected past the full line, or whose Estimate is over about three hours,
     takes _own plan first_: the judge writes a plan of its own before it reads the session's, so that its plan
     owes nothing to the session's. Two messages to one agent, the second sent once the first is answered, to the
     same agent and never a fresh dispatch, which would hold no plan to compare (in Claude Code, `SendMessage`
     to the agent's id).
     The first carries the goal in the human's own words, quoted, with what they said about time and priorities,
     the goals the task cites, and the instruction not to open the task's work file, the task list or the log; not
     the task line where it
     states the solution, and not a record's summary of what the session proposed. The judge returns its own plan
     and Estimate in a few lines.
     The second is the plan review as the bullet above has it, with one question ahead of the double-loop
     question: where do the two plans differ, the Estimates included, and what is the weakest point of the
     session's? What it answers is findings, taken in step 3.
     New for a follower (user-ck/PLR-20261221-01). That record words it as every full-tier plan; a full-tier plan
     below both lines, such as a small edit to a gate path, keeps the one message, for the reason
     user-ck/PLR-20261222-02 gives.
   - any other plan holding a question: one reviewer on a cheap language model, given the task and the plan, on
     its questions alone.
2. Every reviewer asks of each question: can it be answered from the repository, its decision records, or its
   log; is it reversible enough for the doer to decide and record as an assumption; does it carry lettered options
   with a recommendation.
   A question that fails is answered in the plan as an assumption, or fixed, and never reaches the human.
3. Verify, apply, or decline each finding as the gate's Procedure says, in the plan itself.
4. A run that confirmed a finding appends one `t_qa` record tagged `qa-gate`, related to the task, landing with
   the plan's commit.
   No verdict and no trailer: a plan commit takes no gate of its own, this review is its gate.

At landing, the full gate reads the plan, its Direction, and its Departures with the diff; a departure from the
plan that neither Direction nor Departures records is a finding.

## Local

What stays in the project's own file of this name, because it names the project's goals or choices:

- **The goals** a plan serves, named for the judge: chad-project-kit/PG-08 (confidence in agent work at low review
  cost) and chad-project-kit/PG-04 (compose with existing systems), which the model's Reuse skills section carries
  for every project.
- **`#bychad`**: whether the project uses the tag; a project with no human named Chad renames it under its own
  language table.
- **The cheap language model** the question-only review runs on, when the project pins one.
- **Plan sections** the project adds beyond the four above, and any work-file shape of its own.
- **The three numbers**, when they differ from the defaults here: about an hour, past which a task gets a plan and
  the plan goes to the judge; about three hours, past which the plan takes own plan first; about ten times the
  Estimate, where a build stops. The two hour lines are guesses of the user-ck session that proposed them
  (user-ck/PLR-20261221-01).

## Changing this file

As for the QA gate's file, its Changing this file says how a change here lands;
the projects tracking `main` take it at the merge;
those naming a hash move by changing it. The plan's shape is the model's Tasks
section, so a change here is likely generic: check whether it is routed to chad-project-kit as well (PG-002).
