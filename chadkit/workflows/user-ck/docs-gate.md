<!-- Local copy of shared workflows (user-ck/PD-004): chadkit/workflows/docs-gate.md
at user-ck@448556b6f160816bf3ea7dde6bd58dada38514fc, written by user-ck's user-claude/scripts/copy-shared-workflows.sh;
edit the source, never this copy. -->

# Documentation gate

- Role: the main session, as the QA gate's manager; it dispatches `docs-gate-reviewer` as reviewer and judge (Roles).
- When: a QA gate run on a change to prose a reader acts on (Which changes take the focus).
- Produces: the QA gate's record and trailer, each finding under a question's name.

The QA gate's documentation focus, as one shared file, read by the session acting as gate manager in a project
and by the agent that runs the focus: which changes take it, what the reviewer and the judge ask of prose a reader
will act on, what the brief and the record carry for it, and the language model that reads it. The procedure is
the QA gate's, [qa-gate.md](qa-gate.md): roles, tiers, brief, verify, apply, checks, record, stamp, improve. This
file amends that procedure where its sections say so: the light tier's language model (Language model), the
dispatch for a mixed change (Which changes take the focus), the brief's item 2 (The brief), the agent's output
and what the record keeps of each finding (Findings), the tags a record carries (Tracked issues), the record's
Summary (Record), and a rerun before a change to the focus itself lands (Changing this file). Where the two files
differ, this one wins for a change that takes the focus, and [qa-gate.md](qa-gate.md) points here (PT-007, step 5). A
documentation gate run is a QA gate run with this focus, and it leaves the QA gate's record and trailer. Chad's
projects share it (PG-001) because the finding classes under Questions each came out of a gate run in one project
and a lesson, a standing question or a check in another.

A project adopts this file by reference, as it adopts the QA gate (PD-003):

```yaml
workflows:
  qa-gate:
    from: user-ck@main
    ...                        # `local:` here opts in to a local copy of shared workflows (PD-004); this
  docs-gate:                   # file and docs-gate-reviewer are then copied too, from the commit below
    from: user-ck@main           # this file as merged into user-ck's main; a hash to stay behind, or until it is there
```

chadkit 0.6.0 accepted any key under a workflow name it does not know (user-ck/PLR-20261020-02) and 0.7.0 does
too (`validate` exit 0 on 2026-10-26), so the key passes and nothing resolves it; the reader does, as for the QA
gate. The project's local parts live under a `Documentation` heading in its own local gate file, the one the QA
gate's opening names, so a project keeps one; the parts are listed under Local. A project moves as the QA gate's
file says: tracking `main` takes each change at the merge, a hash moves by changing it and reading the diff.

## Which changes take the focus

A change takes the documentation focus when any of these holds:

- the requester names it;
- every file the diff changes, leaving out [chadkit/tasks.md](../tasks.md), [chadkit/log.md](../log.md),
  [chadkit/work/](../work/) and the handoff file as the QA gate's Tiers do, is a prose file: `.md`, `.txt`, and
  whatever the local parts add. Such a change takes this focus in place of the correctness focus;
- a mixed change's prose lines alone reach the QA gate's light floor. The prose files then take this focus in a
  dispatch of their own, beside the code reviewer, as the QA gate's step 2 allows: two reviewers with different
  focuses, never seeing each other's findings.

A mixed change whose prose lines stay below the floor does not take the focus: the gate's one reviewer, on the
gate's language model, carries the Questions below as a brief item. The tier is the QA gate's, by the QA gate's
rules; nothing here raises or lowers it. On the light tier the one validation line stays the QA gate's. A
`tiers: off` project runs this focus in its one tier.

## Language model

A change that takes the focus is read on the language model named here, on either tier: this amends the QA
gate's Roles, where a reviewer dispatched alone on the light tier runs on a cheap language model. The choice is
the user's; Chad's is Claude Opus 5.5 for reading prose, made 2026-10-25 and first declared as chadnorwood.com's
`docs-model` variant, which this file replaces. The agent definition pins the model id, so a dispatch names no
model. The record names the language model the run used, as the QA gate's Roles ask, not the one the definition
pins: a model named at dispatch, or `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` set, takes precedence over the
definition (Claude Code's
subagents reference, in [the work file](../work/PT-007.md)), and a record naming a model this paragraph does not
is drift to explain. A new model is one edit to the definition and one to this paragraph, in that order.

## Roles

The QA gate's two roles, held by the agent `docs-gate-reviewer`: a definition here,
[agents/docs-gate-reviewer.md](agents/docs-gate-reviewer.md), reached through a file link from `~/.claude/agents/`
(PT-018, amending
PD-002), that pins the language model, names this file as its
reading, adds the rules under Questions that are the focus's own, and otherwise follows `qa-gate-reviewer`'s
definition by reading it, so the two definitions never hold a second copy of the same rule (PT-004's constraint).
In a project holding a local copy of shared workflows, Claude Code reads the tool-written copy under the project's
`.claude/agents/` instead, the project's agents taking priority over the user's (PD-004, PT-019).
The definition's content is ChadKit truth drafted here, as
[PT-007/docs-gate-reviewer.md](../work/PT-007/docs-gate-reviewer.md), and kept at the path above since PT-018, the
only copy edited; the draft is history.
Dispatch it by that `subagent_type`, never as a
fork, so Claude Code's cost and token records carry `agent.name` for it: the real name where
`OTEL_LOG_TOOL_DETAILS=1` is set, as Chad's hosts set it, and `custom` otherwise
([monitoring usage](https://code.claude.com/docs/en/monitoring-usage), read 2026-10-27), which is what costs
documentation runs apart from code runs. A session started before the
definition existed dispatches a general-purpose subagent given the definition's prompt on the definition's model;
the record says which.

## The brief

The QA gate's brief, with one addition to item 2: for each document the change touches, the question it answers
and who asks it. A privacy policy answers who receives the user's data, for someone about to consent (user-ck
PLR-20261022-02); a setup guide answers how to install, for someone at a terminal; a decision record answers
why, for a maintainer a year on; a work file answers where this stands, for the doer resuming. The local parts name
the audience of each document class the project holds; a document outside those classes states its own in its
first paragraph, and one that states none is a finding.

## Questions

What the reviewer asks of every document the change touches, in the order it applies them: the question a
document answers first, since it decides what every other claim is checked against, then the checks whose
classes gates have confirmed most, then the ones that rest on a rule rather than a run. Each finding names the
file and line, quotes the claim, and says what it was checked against. Each question says where its class was
confirmed; one confirmed in one project only is a shared question because a second project asks it as a lesson,
a standing question or a check, and says so.

1. **The claim against the question.** Each claim is verified first against the question the document answers
   and its audience, then against the tree. A fact true of the tree can still be the wrong test: a policy saying
   data stays on the user's computer was called false against a design doc that commits state to git, and was
   right (md2gdoc/PLR-20261022-02, the lesson recorded here as user-ck/PLR-20261022-02). One project's run; the
   brief's audience line above is what makes it every project's question.
2. **Facts against the tree.** Counts, names, paths, commands, options, dates, versions, and status words such as
   built, tested, done: each reproduced or refuted. One spike record carried eight factual errors and one task
   record two miscounts (chadnorwood.com/PLR-20261026-01, PLR-20261025-02); a feature table said tested where no
   fixture proved it (md2gdoc/PLR-20261021-05).
3. **Sources.** Every assertion a reader could doubt names its source, linked: a repository file, a record id, a
   commit, or a URL; an assertion with no possible source is marked as the author's opinion or the doer's choice.
   Every citation resolves and says what the text claims (md2gdoc/PLR-20261021-05 and PLR-20261021-07, confirmed
   twice and made a check there as md2gdoc/PT-015; the first run of this file on its own draft confirmed four
   more, user-ck/PLR-20261026-01). A repository file named in prose is a link to it (user-ck/PLR-20261022-01); that
   half belongs to the project's checks script as the linked-references check, which md2gdoc has and the others
   adopt (PT-007, step 7); where the script has it, the reviewer leaves it there. Tracked as `#source-links`
   (user-ck/PLR-20261027-01); the split is kept (user-ck/PLR-20261028-01).
4. **Strength of claim.** Overstated: `and` for a source's `and/or`, `serves` for an app answering 403
   (chadnorwood.com/PLR-20261025-02), tested for built (md2gdoc/PLR-20261021-05). Understated or hedged where the
   source is certain. A quality word with no measurement behind it, fast, robust, simple, names one or goes. A
   choice the doer made written as the human's (chad-project-kit/PT-113, confirmed twice there).
5. **Truth left standing.** What the change supersedes elsewhere: a README, a design document, a decision record,
   a feature table, a work file. Each is updated, or the correction is dated rather than history rewritten.
   Pre-spike truth left where a builder reads first was named in a verdict's Consistency subscore (md2gdoc
   PLR-20261021-07); git-forgejo asks it of every change as PG-002's standing question. In a mixed change, a
   behaviour the code changed with no document changed is the same finding from the other side.
6. **Terms.** The `language.md` Term and Avoid columns; a concept used more than once has one name, defined once
   and reused verbatim; a concept that will recur and has no row. From the ChadKit model's Ubiquitous Language
   and Chad's writing rules, not from a run; `chadkit language check` catches the Avoid column, the reviewer the
   rest.
7. **Shape of the class.** A decision record has context, considered options, decision, consequences, a status and
   a date (the model's Decisions section; chadnorwood.com/PLR-20261026-01 added Considered options after the
   fact, one project so far); a work file has a done-when; a workflow has roles, procedure and record; a README
   says how to install, how to use, and where truth lives. A document that teaches, instructs, describes and
   explains at once serves none of its readers; one mode per document, or one per clearly separated section
   (Diátaxis, see [the work file](../work/PT-007.md)).
8. **Repetition.** Every sentence adds information; a restatement, a preview of the section, or a closing that
   says it again is a finding naming the sentence, not a rewrite. From Chad's writing rules, not from a run.

Mechanics a script can check, line length, em dashes, heading anchors, links that resolve, are the checks script's
(QA gate step 6). The reviewer reports them only where the project has no such check, as one finding naming the
missing check rather than a list of lines. The QA gate's brief item 3, the diff's shape, applies unchanged.

## Findings

Each finding the agent reports opens with the question it belongs to by its name, `Q-question`, `Q-facts`,
`Q-sources`, `Q-strength`, `Q-stale`, `Q-terms`, `Q-shape`, `Q-repeat`, or `unclassed`, and the tracked issue's
tag when one applies, then the file and line, the claim quoted, what it was checked against, and confirmed or
unverified. The names are stable when a question is added or retired, where numbers would not be; the numbers
above order the list only. The manager's record keeps the name and the tag on each finding it lists; a project's
checks script may refuse a record that names none, as user-ck's does (user-ck/PT-030). The point is
counting: `grep -o 'Q-[a-z]*'` over the logs of the known installs says which classes fire where, `unclassed` is
the list of candidates for a new question, and a question that has fired in no project between two improvement
rounds on this file (PT-008) is retired.

## Tracked issues

What Chad follows across projects about documentation is a tag: one row in [language.md](../language.md) with
the `tag` scope, carried by every `t_feedback` about it, every finding the gate confirms on it and every `t_qa`
whose findings include one. The brief's item 1 does not surface them: `chadkit task info` reaches records
through the tasks they name, and a record's own tags say nothing to it (chad-project-kit, `brief.py`, read
2026-10-27). So the manager adds them to item 2: the last records carrying each tag the change could touch,
and the reviewer reads the issue's history there:

```bash
grep -B1 -A6 '#exec-summary' chadkit/log.md
```

Whether
`task info` should pull records by a tag the task carries is a generic ask for chad-project-kit (PG-002), noted
in PT-007. `grep -c` across the known installs is an issue's trend. The first two are `#source-links` and
`#exec-summary` (user-ck/PLR-20261027-01). A tag that has fired in no gate between two improvement rounds on this
file, while a gated change in that window held what the issue tracks (a document of the class, a line with a source),
is retired with its row; a window with none is no verdict (user-ck/PLR-20261110-05).

## Classes

A document class shared across Chad's projects, with the question it answers, who asks it, and what good looks
like, each line citing the feedback it came from. The reviewer holds a document of the class against each line
and reports per line: followed or not. Feedback Chad gives on a document of the class is a `t_feedback` tagged
with the class's tracked issue, and it adds or sharpens one line here, citing the record, so the next gate holds
the next version against it; a second feedback record on the same point means the line was unclear and is
rewritten, never repeated. A class one project alone has is an entry under that project's Documentation heading.

- **Executive summary** (`#exec-summary`). Answers: what does this mean for my goal, and what do I now decide or rely
on? Asked by the person who decides but did not do the work and may read nothing else. Good: one to three sentences,
in the reader's terms rather than the work's, saying what they can now rely on and what is theirs to decide; nothing
the body already carries (user-ck/PLR-20261027-01); no implementation detail and no restatement of the task (Chad's
agent rules file, its BLUF section, defers to this entry for a document's executive summary, user-ck/PT-025). Not
followed: a
summary that narrates what was done, names files
or commands, or leaves the reader to infer what changed for them.

## Evidence

What the focus leaves behind for an improvement round on it (PT-008) or on a project's documents, in three kinds,
so a round can say whether documents got better by a measure, better at following the rules, or better to Chad.

- **Objective**, checkable without taste: per run, from the record, findings per question name and per tracked issue,
  the refuted count, the language model and the tokens each dispatch reported; the cost from telemetry by `agent.name`
  (Roles) where the host exports it; across runs, the trend per project; the known-answer reruns and their misses
  (Changing this file), evidence about the agent rather than the documents. Outcomes: a document a reader acted on and
  found wrong, a `t_qa` tagged `#outcome` and the issue's tag, a measure of what the gate missed. The time from a
  feedback record to the next version that follows it.
- **Rule-bound**: per class bar line, followed or not, per run, which Record below asks for; feedback records per
  class, and for each whether the next version followed it.
- **Chad's own**: his hand edit after a gate. The difference between the gated version and what he changed by hand is
  the signal of voice and priority PT-009 needs, in the doer's judgement, and nothing else records it: whoever notices
  it writes a `t_feedback` with the class's or issue's tag, naming the commit that holds the edit, or the file and
  date for an edit made outside git (the first such edit, user-ck/PT-023, left a record with neither,
  user-ck/PLR-20261110-05). His
  one-word verdict on a document, good, mixed or bad, is feedback: a `t_feedback` with the class's tag, as Classes
  says, not an outcome. user-ck/PT-009 is meant to be built on these.

## Record

The QA gate's `t_qa` record, with two additions to its Summary after the gate revision: `focus documentation` and the
fixed shape `docs-gate user-ck@<short hash>` (the commit `workflows.docs-gate.from` names or its branch resolved to, as
the QA gate's record asks). The language model and the tokens each dispatch reported are named as the QA gate already
asks, and the effort level when a dispatch or the environment set one other than the definition's; for a document of a
listed class, each bar line's result, followed or not. The tag `#qa-gate` stays, with each tracked issue's tag the
findings carry added; the trailer stays `QA-Gate:`. A documentation run is a gate run, and a count of gate runs includes
it.

## Local

What stays in the project's local gate file, under a `Documentation` heading:

- **Prose formats** beyond `.md` and `.txt`, when the project has them.
- **Audience** of each document class the project holds, one line each, for the brief.
- **Questions** the project adds, such as smb-reports' report claims against its pipeline rules.
- **Variants** declared on this focus; a project that declared `docs-model` drops it on adoption, since this file
  says the same.

## Changing this file

As for the QA gate's file, its Changing this file says how a change here lands;
the projects that follow it take it at the merge or by changing the hash they name. A gate run on
a change to this file's Questions or Classes, or to the agent definition, keeps the scope as it was dispatched: a patch
in the task's folder under [chadkit/work/](../work/) named `known-answer-NN.patch`, with the commit it applies to in
the record, committed with the change. Its record is the answer key for what that run found. Before the next change to
any of the three lands, the agent is rerun on each kept known-answer patch against its base commit, each rerun named in
the landing record with the tokens it reported (user-ck/PLR-20261028-01), and a finding it no longer makes is reported
with the change; one miss by an agent that is not deterministic is a note; the same miss on a second rerun is a finding
against the change, unless a rerun on text before the change also missed it, which makes it the agent's own, named
once in the record that first called it so and not re-reported after (user-ck/PLR-20261110-05). The reruns are owed by
a change to a
question's text, a class's bar line or the definition, not by a citation, a provenance clause or a sentence elsewhere
in Questions or Classes: eight reruns found no miss that was a change's (user-ck/PLR-20261110-05). What an improvement
round on the focus
reads is Evidence (user-ck/PT-008); this file sets no
review cadence of its own. A question joins this list once a gate has confirmed its class in one project and a second
project asks it, as a lesson, a standing question or a check; a class one project alone has met is that project's local
question. A change any ChadKit user would want is routed to chad-project-kit as well (PG-002); the Questions are of that
kind, and PT-007's step 6 routes them.
