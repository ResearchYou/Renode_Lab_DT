# o13 prediction: the eighteen graded rows after the baseline repair

Committed before the first `lab build` of o13. Head of the worktree before this commit is
`fa605b3f` (items 1 and 2; of item 2's files only the tool `trusted/tools/margins.py` goes into
the image, and the grader never calls it). No check, limit, draw, statement or EXPECTED changes
in o13. Two files that go into the image differ from the o12
images: `trusted/tools/validate.py`, whose `LEVEL_BASELINE` now holds what a graded run of the
untouched starter passes (only `trusted-inputs` and `build`: the host suite is red and ends the
run before any flight), and `trusted/tools/margins.py` (tool only). The baseline changes the
`task` block and the "checks beyond the starter" sentence of every report, and no check result.

## Rows of item 4, as o12 measured them

The eighteen rows are the graded o12 rows under `~/lab-runs/o12/l{1,2,3}-rows/table.tsv`
(images `underdeck:o12-l1`, `o12-l2`, `o12-l3`, commit `5e79c5e4`; seeds 1, 1, 2 for the reference
and 1, 2, 3 for the starter). Reference rows pass every check; starter rows fail `native-tests`
with 13 checks not run. Seconds and failed checks are those o12 measured.

| Level | Label | Exit | Verdict | Failed checks | Seconds (o12) |
|---:|---|---:|---|---|---:|
| 1 | `reference@s1` | 0 | pass | - | 76 |
| 1 | `reference@s1-again` | 0 | pass | - | 73 |
| 1 | `reference@s2` | 0 | pass | - | 94 |
| 1 | `starter@s1` | 1 | fail | `native-tests` (13 not run) | 20 |
| 1 | `starter@s2` | 1 | fail | `native-tests` (13 not run) | 21 |
| 1 | `starter@s3` | 1 | fail | `native-tests` (13 not run) | 22 |
| 2 | `reference@s1` | 0 | pass | - | 77 |
| 2 | `reference@s1-again` | 0 | pass | - | 84 |
| 2 | `reference@s2` | 0 | pass | - | 93 |
| 2 | `starter@s1` | 1 | fail | `native-tests` (13 not run) | 22 |
| 2 | `starter@s2` | 1 | fail | `native-tests` (13 not run) | 20 |
| 2 | `starter@s3` | 1 | fail | `native-tests` (13 not run) | 20 |
| 3 | `reference@s1` | 0 | pass | - | 87 |
| 3 | `reference@s1-again` | 0 | pass | - | 86 |
| 3 | `reference@s2` | 0 | pass | - | 86 |
| 3 | `starter@s1` | 1 | fail | `native-tests` (13 not run) | 20 |
| 3 | `starter@s2` | 1 | fail | `native-tests` (13 not run) | 20 |
| 3 | `starter@s3` | 1 | fail | `native-tests` (13 not run) | 20 |

## Checks beyond the starter the reports will now show

With the baseline at `trusted-inputs` and `build` (2 of 16 checks at every level), the task block
of `results.json` has 14 checks beyond the starter at every level (was 10 of 16 at levels 1 and 3,
3 of 16 at level 2). An untouched graded starter passes none of those 14, and the reference
passes all 14:

| Level | Untouched starter report sentence | Reference report sentence |
|---:|---|---|
| 1 | `task progress 0 of 14 checks beyond the starter` | `task progress 14 of 14 checks beyond the starter` |
| 2 | `task progress 0 of 14 checks beyond the starter` | `task progress 14 of 14 checks beyond the starter` |
| 3 | `task progress 0 of 14 checks beyond the starter` | `task progress 14 of 14 checks beyond the starter` |

## Why no verdict can move

Nothing that judges a flight or the host suite changed: the reference and starter firmware, the
plant, the limits, the statements, the host suite and EXPECTED are identical to o12, and
`LEVEL_BASELINE` is read only by `Results.baseline()` to compute the task block and report
sentence, never by a check's pass/fail decision.
