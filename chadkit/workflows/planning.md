# Planning

How a task gets a plan before it is built. The procedure is the shared planning file, user-ck's
`chadkit/workflows/planning.md` at the revision `workflows.planning.from` names in
[chadkit/config.yaml](../config.yaml), adopted 2026-12-22 on Chad's word (PLR-20261221-04); this file holds only this
repository's parts, the shared file's Local list. No copy of the shared file is in the tree yet: the copy script
that writes [user-ck/](user-ck/) brings it at its next run, after Chad's merge of user-ck (PLR-20261222-05). Until
then a session reads it with
`git -C <user-ck's path> show main:chadkit/workflows/planning.md`.

## Local

- **The goals** a plan serves, named for the judge: the task's own goals in [chadkit/goals.md](../goals.md), with
  the standing questions of [qa-gate.md](qa-gate.md).
- **`#bychad`**: not used here.
- **The cheap language model** of the question-only review: sonnet.
- **Plan sections added here** until the shared file holds them, the ones PLR-20261221-04 says it will add, taken
  early on Chad's word to adopt it (PLR-20261222-02):
  - **Estimate**: the hours the build is expected to take, and the time it started, written in the work file.
  - A build that reaches about 10 times its estimate stops, plans again and tells Chad.
  - A plan estimated over about an hour takes the plan review whatever its tier, as Chad agreed in the record
    PLR-20261221-04 cites.
  - The plan review's checker sketches a plan of its own from the goal before it reads the session's.
