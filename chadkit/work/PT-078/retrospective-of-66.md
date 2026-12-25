# Retrospective of PT-066 - Test examples file

PT-066 gave a sync that refuses an edit it cannot write where it used to replace the whole gdoc, and that, replayed
offline on a model of the gdoc, writes four of five of this repository's real commits by edits. Most of its fifteen
days were counted on edits made up for the test, not on the edits Chad makes. What release 0.2.0 still needs is not
yet counted, and two recommendations below turn around a direction Chad gave: both are his to decide.

Asked by Chad, 2026-12-17 (PLR-20261217-03), task PT-078. Read from this repository's files and commits alone; no
sync was run and no Google API called. One run was made, offline:
[tests/roundtrip/replay.py](../../../tests/roundtrip/replay.py) `--mode built --unit whole` at 8cbf18c. The
double-loop review is PLR-20261217-06 in [chadkit/log.md](../../log.md).

## What it was and what it became

Counted from `git log --grep='^PT-066'`, the two ends of it, the log and [PT-066.md](../PT-066.md).

| | Asked, 2026-12-03 | Closed, 2026-12-17 |
|---|---|---|
| The task | one md of cases, synced to a gdoc, for Chad to mark | that, and the design, the build and the tests of 0.2.0 |
| Commits | 1 | 26, with 26 gate records, one of them of twenty review passes |
| Done when | Chad has marked 67 cases | changed 3 times; closed with 66 of 342 real commits refused |
| [md2gdoc.py](../../../md2gdoc.py) | 3,158 lines | 16,045 lines |
| Python under [tests/](../../../tests/) | 4,242 lines | 50,967 lines, and 561 files of the round-trip record |
| Session hours | none planned | 126 counted up to 2026-12-15, the last two and a half days not counted |
| Chad's part | mark cases | 24 feedback records, at least 7 of them on how the work was run (cause 5) |

## What it took from Google

![The requests md2gdoc's Google Cloud project took in 14 days](Screenshot_2026-12-17_15.23.48_PT.png)

Chad's screenshot of 2026-12-17: 868,781 requests to the Google Drive API and 202,645 to the Google Docs API in 14
days, 1,071,426 in all, nearly all in the first days. It counts everything the project sent, Chad's own syncs too.

| When | What ran | Gdocs made and trashed | Calls to Google |
|---|---|---|---|
| 2026-12-04 to 12-06 | the recorder, with no cap at first, then 3 gdocs a case | about 2,800, then 327, then 942 | 323,278 counted for the last recording alone |
| 2026-12-07 to 12-09 | the write-side pilot and step 3's run, a ceiling on gdocs | 104 and 431 | not counted here |
| 2026-12-12 to 12-17 | five live runs, each with a cap, a ledger and a list of what it must prove | 191 | 4,864 |

The five capped runs are under half of one percent of the project's requests, and these were found in them: Google
drops the code block mark from inserted text, refuses a delete the model applied, and ticks the new boxes of an
insert of several items. The recording was not wasted: the model of a gdoc, on which the replay and the writer's
offline tests run, is held to the round-trip record ([tests/test_docmodel.py](../../../tests/test_docmodel.py)), and
hundreds of live tests were Chad's direction (PLR-20261204-04). What the table shows is the price of a run with no
cap on calls. The counts are in [PT-066.md](../PT-066.md) and
[tests/roundtrip/README.md](../../../tests/roundtrip/README.md); the first row's 2,800 is PLR-20261205-02's.

## Why it was too big

1. **Three tasks ran under one id with no end.** On 2026-12-04 the test file, the round-trip test (PT-064) and the
   rebuild (PT-063) became one plan under PT-066, with no new tasks, each commit ending "the tasks stay open". That
   was Chad's direction and the session agreed to it (PLR-20261204-04). Its cost showed later: nothing could
   finish, so nothing showed how far along the work was, and the done-when moved three times.
2. **Progress was counted on the wrong edits.** The round-trip record holds one of each kind of edit on small cases.
   On 2026-12-15 it read 1,619 of 1,812 md edits meeting the goal, 89 in 100. The count on real commits, first made
   that day and a test since the next, read 63 of 342 written, 18 in 100. The review of 2026-12-02 had already said
   that every task that changed the script came from a diff Chad met in his own use (PLR-20261202-03); the plan did
   not start there.
3. **The request shapes to prove were picked from made-up edits.** md2gdoc sends a request only in a shape a live
   run proved (PD-006). After the first three capped runs the builds moved 46, then 33, then 2 recorded edits an
   hour. Once the shapes were picked from real commits, the fourth run and its build moved the real commits written
   from 63 to 264 by the next day, under the same strict rule.
4. **Every step paid the whole review.** A step that touched a decision record or the README took the full gate:
   seven passes on the design (PLR-20261207-04), twenty on code no user could run yet (PLR-20261209-01), the suite
   run again in each. The passes found real faults, a doubled line and a whole table lost among them; the cost was
   one full review for each small repair.
5. **The session did not question its own process.** At least seven times Chad set or changed how the work ran: one plan
   (PLR-20261204-04), too slow (PLR-20261209-02), what the pages are for (PLR-20261210-01), too many details
   (PLR-20261211-04), no stops for approval (PLR-20261212-01), edge cases later (PLR-20261215-03), should the plan
   change (PLR-20261215-06). The gate changed the method once, a design measured by a simulation
   (PLR-20261207-04), and its judges twice called the recorded edits the right foundation (PLR-20261204-05,
   PLR-20261205-02); none asked what Chad's own edits show. The plans of 2026-12-04 and 2026-12-12 carried no
   hours, so nothing said they were over.

## What we learned

| Keep | Where it showed |
|---|---|
| The replay of real commits is the measure | [tests/roundtrip/replay.py](../../../tests/roundtrip/replay.py); 63 to 274 of 342 written in two days |
| A live run has a cap, a ledger and a question | the table above |
| A bar is set before its test | the looser proof rule, rejected on its own numbers, 2026-12-17 (PD-006) |
| A design is measured by a simulation in the tree | PD-005, passed on the seventh review (PLR-20261207-04) |
| Chad answers one table, `fix`, `accept` or `low` | [tests/test-misses.md](../../../tests/test-misses.md), PLR-20261211-04 |
| A rare, hard case is listed and left | [PT-076.md](../PT-076.md), PLR-20261215-03 |
| One commit and one gate run for a finished piece | 8cbf18c: plan steps 3 to 5 landed as one |

Where the build stands, all of it on the model of a gdoc, a commit standing in for one of Chad's syncs:

- [chadkit/tasks.md](../../tasks.md), the file Chad syncs most: 73 of its 86 commits written, 13 refused, 11 of
  them first at a ticked box. All 11 already wait in [PT-076.md](../PT-076.md): 9 change or add a `[?]` or `[/]`
  mark or move tasks to a list's top, by Chad's word (PLR-20261217-02), and 2 the session moved there with their
  cause not traced ([PT-066.md](../PT-066.md), "Step 4 of the plan of 2026-12-15 built").
- The other 53 refusals are in the README, the documents under [docs/](../../../docs/) and
  [chadkit/language.md](../../language.md), none of which [PT-066.md](../PT-066.md) lists among the files Chad syncs.
- The client files outside the repository, two reports Chad syncs among them, are mostly not measured: the model
  does not build 26 of their 32 commits, 25 of them for the HTML they hold.
- The session's reading, not measured: a refused sync leaves its edit in the md, so the next sync is refused too
  until `sync --replace`, and in use the share refused may be higher; a sync smaller than a commit may be refused
  less, as edits alone are, 93 of 704.

## Recommendations

1. **Measure by real edits from the first day a model of the gdoc can run them.** A task that changes what a sync
   writes takes its done-when from the replay's count on the files Chad syncs, set before the build.
2. **One task, one done-when.** When Chad's direction changes it, the task is closed or resolved and the next one
   opened. A plan over several tasks is a feature, as [PT-062.md](../PT-062.md) is, and its tasks close one by one.
   This turns around "one plan, no new tasks" (PLR-20261204-04); his to decide.
3. **Every plan step carries an hours guess,** as the plan of 2026-12-15 began to. At about five times the guess,
   a number the session chose, it stops, plans again and tells Chad what it changed, without being asked.
4. **No run on Google without a cap on calls.** The recorder,
   [tests/roundtrip/record.py](../../../tests/roundtrip/record.py), counts gdocs in a ledger and stops at 990, but
   caps no calls; it takes the call cap of [tests/roundtrip/live.py](../../../tests/roundtrip/live.py) before it
   runs again.
5. **A task lands as one commit with one gate run.** Its steps are built on a task branch and judged there by the
   tests and the replay; the documents are written once, at the end, a decision record and a test's bar before the
   build. This turns around "Each step is one commit, made when its review has passed" (the plan of 2026-12-04); his to
   decide.
