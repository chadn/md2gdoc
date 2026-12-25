# Planning

How a task gets a plan before it is built. The procedure is the shared planning file, user-ck's
`chadkit/workflows/planning.md` at the revision `workflows.planning.from` names in
[chadkit/config.yaml](../config.yaml), adopted 2026-12-22 on Chad's word (PLR-20261221-04); this file holds only this
repository's parts, the shared file's Local list. The shared file's copy is
[user-ck/planning.md](user-ck/planning.md), written by user-ck's copy script (PLR-20261222-05).

## Local

- **The goals** a plan serves, named for the judge: the task's own goals in [chadkit/goals.md](../goals.md), with
  the standing questions of [qa-gate.md](qa-gate.md).
- **`#bychad`**: not used here.
- **The cheap language model** of the question-only review: sonnet.
- **Plan sections**: one, **Proof on Google**, the line after the Estimate, in a plan that changes what md2gdoc sends
  to Google or what a gdoc holds ([the API constraint](../../docs/design.md#the-api-constraint)). It names (a) the
  requests the build needs that no recorded run proves, read with no call to Google from what the proof rule
  (`proven()` in [md2gdoc.py](../../md2gdoc.py)) sends on the model of a gdoc; and (b) the md edits next to what the
  change alters, before, after and inside it, that the change makes refused, by
  [tests/test_content.py](../../tests/test_content.py) run on the model once the change's first step is built. Where
  either names one, the Estimate counts the capped run on Google that proves it, and the maintainer is told before
  the rest is built. Asked in PLR-20261222-10. The case that showed it is PT-059: its step 0 read only the requests
  the change sends itself and passed, and its build then found edits beside the new label refused; the task left
  release 0.2.0, and finishing it needs about 9 more hours and a run capped at 18 gdocs and 800 calls
  (PLR-20261222-09).
