# QA gate

The independent adversarial examination a change takes before it lands, and the record it leaves. The procedure is the
shared QA gate file, user-ck's [chadkit/workflows/qa-gate.md](user-ck/qa-gate.md) at the revision
`workflows.qa-gate.from` names in [chadkit/config.yaml](../config.yaml); this file holds only this repository's parts,
the shared QA gate file's Local list. The shared files, the roles folder [user-ck/roles/](user-ck/roles/) and
the agent definitions, the two reviewers, the builder and the documenter, are also in the tree, the *local
copy of shared workflows*: [user-ck/](user-ck/) beside this file and [.claude/agents/](../../.claude/agents/), written
by user-ck's copy script from the commit each workflow's `from` resolves to, each headed by its source and commit, so
a clone reads the gate it follows (opt-in: `workflows.qa-gate.local`, PT-043). Thresholds are the shared defaults. A
change that takes the documentation focus follows user-ck's [chadkit/workflows/docs-gate.md](user-ck/docs-gate.md) at
the revision `workflows.docs-gate.from` names, which wins over the shared QA gate file where they differ; its local
parts are under Documentation.

## Which commits take it

- Any commit touching a path where a change can alter what the tool promises or how the gate itself works: the
  README and the feature list, which adopters read; the goals, the decision records, the gate workflow and its
  script. The list lives in one place,
  `workflows.qa-gate.paths` in `chadkit/config.yaml`, so `chadkit doctor` names a commit on them that carries no
  trailer. Everything else, the sync script, its tests and the fixtures, is caught by the line count, which leaves
  out [chadkit/tasks.md](../tasks.md), [chadkit/log.md](../log.md) and [chadkit/work/](../work/) (the shared QA gate
  file, Tiers). Here the count takes [chadkit/work/](../work/) in, by the variant `work-files-counted` below.
- Any commit that adds or changes findings, a plan or a design in a work file, under the light floor too: it takes
  the light gate at least. Whether lines are findings is the session's judgement, and the count above is a rule
  the session applies, as the shared file's size trigger is; no check audits either. A work-file change takes the
  documentation focus, and the correctness focus as well where it states what the tool or Google does.
- Any diff at or above the light floor, on any path.
- Anything a human asks to have gated, by naming the scope and the focus.

## Variants

- `work-files-counted`, since 2026-12-04 (PLR-20261204-04). Departs from the shared QA gate file's Tiers, where the
  line count leaves out [chadkit/work/](../work/). Here the count takes in the work files and their evidence
  folders: a work file is where a task's findings, plan and design are first written, before any other document
  holds them. The task list and the log stay out of the count.

## Standing questions

Beneficiaries: PG-01 a person or agent editing the task list on either side; PG-02 a person or agent who downloads the
one file and runs it on their own machine; PG-03 Chad reading the gate's record and syncing his own md files; PG-04
a user whose file goes through Google's converter; PG-05 anyone reading the repository cold, Chad and a session
resuming.

- PG-01: If I change this on either side, do I get my change back, does a real conflict stop rather than guess, and
  can I get back what a sync replaced?
- PG-02: Could I download this one file, run it on my machine from `--help` alone, with no access it does not need?
- PG-03: Was this examined independently before it landed, does the record show what the examination missed, and
  where the change or its plan rests on edits as evidence, what do my own edits show, the real-edit replay of the
  commits of the md files I sync, each with its state file, and my own syncs, and not only the round-trip record
  and edits written for a test?
- PG-04: Is what survives the round trip proven by a fixture, is what does not survive written down, and does a
  push, pull or sync of an md of rules 2 with `avoid_whole_replace` true leave the whole gdoc in place unless given
  `--replace`, and change no text on its own on either side, the footer and markers aside, changing formatting only
  in and around an edit?
- PG-05: If I read the tree cold after this change, does anything in it, in or out of the diff, say what the change
  made false, and does each concept the change names go by language.md's name, quoted mentions aside?

A hunk that corrects a mention the change made stale, anywhere in the tree, traces to the task's scope under PG-05;
it is not a drive-by edit in the shared file's sense.

## Checks

[scripts/gate-checks.sh](../../scripts/gate-checks.sh) runs `chadkit validate`; `chadkit doctor`, failing on any
health note except a task waiting on a human and a commit with no QA-Gate trailer, which the stamp about to land
resolves; the local copy of shared workflows, user-ck's copy script in check mode where its checkout is present and
`skipped` where it is not; `chadkit language check` on the changed Markdown (printed, never failing; the copies left
out); the sync script's tests under [tests/](../../tests/) when the change touches a Python file or a fixture,
[tests/test_content.py](../../tests/test_content.py) among them, every recorded edit run on the model and failing on
a loss of content against [tests/test-misses.md](../../tests/test-misses.md) and its list
[tests/roundtrip/missed.json](../../tests/roundtrip/missed.json); over
added lines in `.md`, `.py` and `.sh` files, every line of an untracked file that git does not ignore among them
(one not meant to land is ignored or removed first),
no line past 120 characters (the evidence folders under
[chadkit/work/](../work/), the `.out.md` exports under [tests/fixtures/](../../tests/fixtures/), both kept as
returned, and the copies excepted) and no em dash (the copies excepted); and *linked references*: an added line of a
`.md` file that names a file or folder of this repository, in backticks or not, links to it, so a reader lands on the
evidence (the log, the task lines, fenced blocks, the evidence folders and the copies are exempt, and so is a file's
own name inside it, which a synced file's footer holds); and *evidence
citations*: every fixture [docs/features.md](../../docs/features.md) or [docs/similar.md](../../docs/similar.md) cites
exists under [tests/fixtures/](../../tests/fixtures/), and each `tested` row of the features converter table cites a
fixture pair, so a status rests on files and not on memory; and *model version*: [AGENTS.md](../../AGENTS.md) names
the ChadKit model at the version [chadkit/config.yaml](../config.yaml) names. A check that cannot run fails the
script; without the chadkit CLI, a contributor's run, validate, doctor, the language check and the copy check print
skipped and the rest judge the change. It prints the session id the trailer below needs.

## The brief, item 2

The decision records the change touches (`chadkit/decisions/`, cited as `PD-NNN`) and the `language.md` rows for
terms the diff uses. There is no separate rules document: the goals and the decision records are the rules.

## Trailers and telemetry

The `t_qa` summary carries, after the gate revision, the manager's session in the fixed shape `session <id>` where
the id is `$CLAUDE_CODE_SESSION_ID`. The commit carries a second trailer, `Session:` with that id.

## Documentation

The shared documentation focus's Local list, for this repository.

- **Prose formats** beyond `.md` and `.txt`: none. The fixtures under [tests/fixtures/](../../tests/fixtures/) are
  `.md` files, so by the shared rule a change touching only fixtures and their README is all prose and takes the
  focus; a fixture's `.out.md` is Google's output kept as returned, not a claim, so the requester names the
  correctness focus for the fixture bytes as well.
- **Audience**: the question each document class answers and who asks it, for the brief's item 2.
  - [README.md](../../README.md) answers how to install and use the one file and where the rest is written, for
    someone who downloads it and runs it (PG-02).
  - [AGENTS.md](../../AGENTS.md) answers how an AI agent in any tool changes this repository and runs the gate
    before a commit, for a contributor's agent in a clone with neither the user-ck checkout nor the chadkit CLI.
  - [docs/setup.md](../../docs/setup.md) answers how to do the one-time Google Cloud steps and which access each
    setup grants, for a person at the Cloud console and a terminal.
  - [docs/features.md](../../docs/features.md) answers what the tool does and what survives the round trip, for a
    user deciding whether it fits a file (PG-04), and for the evidence-citation check.
  - [docs/design.md](../../docs/design.md) answers why the script is built this way and what is proven, for the doer
    resuming a task and a maintainer asking why.
  - [docs/agents.md](../../docs/agents.md) answers how an agent or a script drives the tool and reads its output,
    for an agent's author and the person installing its hooks.
  - [docs/examples.md](../../docs/examples.md) answers what common markdown looks like after a sync, for a user
    deciding whether it fits a file (PG-04); its footer is the tool's.
  - [docs/concepts.md](../../docs/concepts.md) answers what to understand before the first sync so that nothing
    md2gdoc does surprises them, for someone who just found md2gdoc and will sync their own md with a gdoc, having
    read nothing else; its lines are claims about [md2gdoc.py](../../md2gdoc.py), so the requester names the
    correctness focus as well.
  - [docs/similar.md](../../docs/similar.md) answers what else does this and how this tool differs, for someone
    choosing one, and for the evidence-citation check.
  - [PRIVACY.md](../../PRIVACY.md) answers who receives the user's data, for someone about to consent on the OAuth
    screen.
  - [tests/fixtures/README.md](../../tests/fixtures/README.md) answers what each fixture pair proves and how one is
    made, for someone adding or reading a fixture; a fixture pair under [tests/fixtures/](../../tests/fixtures/)
    answers what Google's converter does to one markdown feature, for the normalizer's tests and for someone reading
    a feature row's evidence.
  - [tests/test-examples.md](../../tests/test-examples.md) answers, case by case, whether what the Doc shows for a
    markdown feature and what comes back is acceptable, for developers, Chad among them, marking it beside its Doc; a
    statement there of what the tool does today is a claim about [md2gdoc.py](../../md2gdoc.py), so the requester names
    the correctness focus as well.
  - [tests/test-misses.md](../../tests/test-misses.md) answers which kinds of edit a sync does not carry as the
    goal of release 0.2.0 asks, for Chad deciding what the release fixes; its counts and names are claims about
    [md2gdoc.py](../../md2gdoc.py) and the round-trip record, so the requester names the correctness focus as well.
  - [docs/limits.md](../../docs/limits.md) answers which md edits are refused and which similar ones are written,
    for Chad choosing what to fix and a user meeting a refusal; written by
    [tests/roundtrip/limits.py](../../tests/roundtrip/limits.py), its lines are claims about
    [md2gdoc.py](../../md2gdoc.py) on the model of a gdoc, so the requester names the correctness focus as well.
  - [tests/test-codeblock.md](../../tests/test-codeblock.md) answers what one edit to a code block looks like in the
    md and in the gdoc before and after a sync, for Chad reading it when he wants; generated from real runs, so the
    requester names the correctness focus as well.
  - The `--help` text in [md2gdoc.py](../../md2gdoc.py) answers how to run the tool from the terminal, for a person
    with the file alone (PG-02); it sits in a `.py` file, so it takes the focus only when a requester names it.
  - A decision record under [chadkit/decisions/](../decisions/) answers why, and what was given up, for a
    maintainer a year on.
  - A work file under [chadkit/work/](../work/) answers where that task stands and what it measured, for the doer
    resuming it and for Chad reading cold.
  - [chadkit/goals.md](../goals.md) answers what every task is judged against, for the judge and for Chad deciding
    whether a task is worth doing.
  - [chadkit/language.md](../language.md) answers which word a concept goes by, for anyone writing here and for
    `chadkit language check`.
  - This file answers which changes take the gate here, what stays local and what the judge asks for each goal, for
    the session acting as manager and for the judge.
  - [chadkit/README.md](../README.md) answers who writes what in that directory, for a session arriving in it. The
    log, the task list and [chadkit/thoughts.md](../thoughts.md) have no audience line: the CLI owns the shape of
    the first two, and the third is Chad's notes.
- **Questions** this repository adds: one, asked of each evidence cell a change touches in
  [docs/features.md](../../docs/features.md): does the cell name where the proof is, say what survives or is lost,
  and leave the rest to its source, as the rule in that file's opening asks? A finding under it is a `Q-repeat`.
  [docs/similar.md](../../docs/similar.md) is not asked it: a cell there holds its claim and the citation together,
  with no cell of its own for the evidence.
- **Variants** on the focus: none; no `docs-model` variant was declared here.

## History

Adopted 2026-10-21 (PT-010) with the shape of smb-reports' local file, at the shared revision current that day; the
revision followed is always the one the config names. The evidence-citation check was added 2026-10-22 (PT-015)
after the mis-cited-evidence class was confirmed four times (PLR-20261021-05, -07, -08 and PLR-20261022-01), and
widened to [docs/similar.md](../../docs/similar.md) 2026-11-06 (PT-042).
Documentation focus adopted by reference 2026-10-28 (PT-032).
Local copy of shared workflows opted in 2026-11-09 (PT-043), the first follower to do so.
The copy widened 2026-12-02 to the roles folder and the builder's and the documenter's agent definitions, at user-ck's
ask (PLR-20261130-01).
The long-lines, em-dash and linked-references checks read untracked files since 2026-12-02 (PT-050).
The question on an evidence cell that restates its source was added 2026-12-02 (PT-046), the class confirmed twice
(PLR-20261110-05, PLR-20261110-07); a written rule and not a check, since whether a cell restates its source is a
judgement a script cannot make, and a length limit would refuse honest cells without catching a short restatement.
PG-04's question asks since 2026-12-03 whether a sync leaves content as it was, after Chad added that rule to the
goal (PLR-20261203-05). The feature list's rows that do not meet it yet are found by PT-064's test and are PT-063's
work where an edits-only file refuses them; the rest have no task yet, and where content ends and formatting begins
is not yet written down ([chadkit/work/PT-062.md](../work/PT-062.md), open questions).
Since 2026-12-11 it asks whether a sync leaves the whole gdoc in place, changes no text on its own and changes
formatting only in and around an edit, after Chad reworded the rule (PLR-20261211-02); a whole replace today fails it.
Since 2026-12-22 it asks that only where `avoid_whole_replace` is true, after Chad reworded the goal
(PLR-20261222-01); where it is false, a whole replace made in place of a refusal passes. PT-063 closed the same
day; the refusals it left wait in PT-060, PT-076 and PT-083.
The linked-references check passes a file's own name since 2026-12-03 (PT-058): the footer of
[docs/examples.md](../../docs/examples.md), the first synced file the check reads, names that file.
The line count takes [chadkit/work/](../work/) in since 2026-12-04, and findings, a plan or a design in a work file
take the light gate at least. Chad said to remove the exception that let a commit of first probe findings land with
no review, flaws its own session had seen among them; it was undone (PLR-20261204-04). Making the folder a gate path
was weighed and not done: a gate path always takes the full gate, 26 of the 34 commits then on the branch touch the
folder, and a light tier that never fires is the failure the shared file warns of. The cost of this choice: a small
change to findings rests on the session's judgement, which `chadkit doctor` cannot see.
The PG-03 question asks what Chad's own edits show since 2026-12-22 (PT-081, asked in PLR-20261217-08): the judge's
double-loop answer twice called edits written for the round-trip record the right foundation (PLR-20261204-05,
PLR-20261205-02), and Review 2 found that no judge had asked what his own edits show (PLR-20261217-06). No script
holds it: whether evidence is Chad's own is a judgement, so the judge asks.
