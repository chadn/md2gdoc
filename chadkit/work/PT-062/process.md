# Release 0.2.0 - the process Chad asked for

## 0.2.0 Summary by Chad

Goal: see [PT-062.md](../PT-062.md), Updated Goal by Chad (PLR-20261211-02).

### Artifacts

- `docs/examples.md` is for users, to show how well things sync; it asks no questions.
- `tests/test*.md` are for developers, to see what works; may evolve.
- A "how changes happen" section in `docs/examples.md` is out of scope but should be revisited after 0.2.0.

### How it's done

1. Docs for users or developers must be scannable, repeated parts as short as possible.
2. A one-time explanation is concise and never ambiguous; no abbreviation to decode.
3. md and gdoc are now officially defined in [language.md](../../language.md) as of 2026-12-11.
4. A generated page says in one sentence which script made it.
5. One step at a time: work through a few cases with Chad and take his feedback before building more.
6. Big-picture solutions, subagents and reviews; lighter reviews for code behind a switch; live replays sampled.
7. The session restates Chad's words when they are unclear to it, and confirms the restatement with him.
8. The session says a thing is true only when it knows it; its reading of Chad's words is marked as its reading.
9. The session pushes back on a direction of Chad's that is costing the goal, when it sees it, with the measure.
10. A task that changes what a sync writes is measured by the replay of real commits on the files Chad syncs.
11. One task, one done-when; a plan over several tasks is a feature, and its tasks close one by one.
12. A plan step carries an hours guess; at about five times it the session plans again and tells Chad.
13. No run on Google without a cap on calls.
14. A task small enough for it lands as one commit with one gate run; its documents are written once, at the end.

### Open

- What `tests/test*.md` are in the end state, and whether their cases keep a line for Chad's judgement.
- Who checks a case in the end: Chad reading the gdoc, a test that runs, or both.

## Background

What Chad asked of the work on release 0.2.0 (PT-062), newest last, kept by the session. A later ask that goes
against a line here is said to him, with the line's date, before it is followed. "Chad, <date>:" lines are his words or
the session's close paraphrase of them; "Known" and "Reading:" lines are the session's and may be wrong.

### What 0.2.0 is for

- Chad, 2026-12-03 (PLR-20261203-01): no whole replace, and for what cannot sync without one a workaround that "may
  not be perfect but must work": a sync never changes content either way, the footer aside; it may change formatting.
  Changed by Chad, 2026-12-11 (PLR-20261211-02): reworded as the Updated Goal in [PT-062.md](../PT-062.md).
- Chad, 2026-12-10: "I want test cases to exist, i want examples of them in test-examples.md or similar so i can know
  what is working or not, and if not working great i can see if workaround is acceptable or not for me (which may be
  no) and for md2gdoc (which may be yes)."
- Chad, 2026-12-10: "for something that needs work, like understanding codeblocks and how they sync in different
  scenarios, we could create hundreds of test cases to see what works, and maybe only a few make it to
  docs/examples.md".

### The two pages

- `docs/examples.md` (PT-058) is the page for users. Chad, 2026-12-10: it shows "examples for users on how md2gdoc
  works", asks no questions, and a user scrolls the doc to see how well a thing syncs "without having to test
  themselves".
- `tests/test-examples.md`, and pages like it such as `tests/test-codeblock.md`: for Chad to know what works.
  Chad, 2026-12-10: "I still don't know what is a good process is or what tests/test-examples.md file should be in
  end state."
- Out of scope for 0.2.0. Chad, 2026-12-10: a section in `docs/examples.md` on "how changes happen" (his gut says
  users will want it) that is similar to 4 parts in `tests/test-examples.md`.

### How the pages are written

- Chad, 2026-12-10: the two things are md and doc; not "file", not "markdown".
  Changed by Chad, 2026-12-11 (PLR-20261211-01): md and gdoc, each a row of [language.md](../../language.md). The
  markers of a conflict are to be named `md` and `gdoc` too (now `api-edited`, `hand-edited`); not built yet.
- Chad, 2026-12-10: "Scannable means quickly recognizing patterns, not trying to read words each time." Repeated
  parts as concise as possible; a one-time explanation concise but never ambiguous. Lines that sit together and
  repeat form a pattern; labels that sit apart are short.
- Chad, 2026-12-10: no abbreviation to decode ("Text before the block", not "Para"). No code block inside a list.
- Chad, 2026-12-10: how a page was made is one sentence naming the script that generated it.
  Known 2026-12-10: `tests/roundtrip/examples.py` writes `tests/test-codeblock.md`; it does not write
  `tests/test-examples.md`, whose 67 cases a session typed on 2026-12-03.

### How the work goes

- Chad, 2026-12-04 (PLR-20261204-04): big-picture solutions, subagents and reviews, no solving one small thing and
  breaking another.
- Chad, 2026-12-09 (PLR-20261209-02): the work took too long; lighter reviews for code behind a switch, live replays
  sampled, Fable subagents only where named.
- Chad, 2026-12-10: one step at a time; "I definitely want to work through a few cases and give feedback before you
  spend too much time doing things." No information outside the discussion; no jumping ahead to solutions.
- Chad, 2026-12-10: "whenever you want to clarify/summarize/improve my words so they are clear to you and
  unambiguous, you should, but confirm with me."
- Chad, 2026-12-10: the session does not say a thing is true unless it knows it; what it reads into his words is
  marked as its reading.
- Chad, 2026-12-10, on who checks a case in the end: "i don't know".
- Chad, 2026-12-11 (PLR-20261211-04): "I want to be able to give high level direction and you track the details."
  He answers one table of what misses the goal, a row per kind of miss, `fix`, `accept` or `low`; he does not mark
  every case. Reading: what only he can give is what the goal means where its wording does not settle it, whether a
  workaround is acceptable to him, and how often an edit happens in his use.
- Chad, 2026-12-11: "It's important to name things correctly, and sometimes names must evolve as we learn more about
  differences." A case is named by the difference that decides its result: "bold applied inside a code block", not
  "bold applied".
- Chad, 2026-12-17 (PLR-20261217-08): "When something goes off the rails like this, you should pushback on any of
  my direction, like direction of 2026-12-04". Reading: the session says so at the time, with the measure that shows
  the cost, and does not wait for a retrospective.
- Chad, 2026-12-17 (PLR-20261217-08): ok to the five recommendations of
  [PT-078/retrospective-of-66.md](../PT-078/retrospective-of-66.md) as practice, "as long as you are sure this is the
  way to go fwd"; lines 10 to 14 above. This changes the direction of 2026-12-04 (PLR-20261204-04): one plan with no
  new tasks, and each step a commit of its own. The session is sure of 10 to 13. Of 14 it is sure only for a task
  kept small by 11: the step reviews of PT-066 found real faults, so a task too big for one review is split, not
  landed whole.
