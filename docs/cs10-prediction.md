# cs10: prediction, written before the first row of the cs10 batches

Reasoning only: the cs10 images have not been built or run yet. The harness now runs the host
suite (`native-tests`, 66 cases level 1, 105 cases level 2) before Renode, and a red host suite
ends the graded run there (`stop_after("host suite")`). The references are the same files as in
cs09; the starters are the step 5 starters with contract comments and, at level 2, empty
`planner.c`, `record.c` and `fault.c`.

| Row (level, tree, seed) | Verdict | Failed checks | Starter baseline measured |
|---|---|---|---|
| l1 reference@s1 | pass | - | |
| l1 reference@s1-again | pass | - | |
| l1 reference@s2 | pass | - | |
| l1 starter@s1 | fail | native-tests (51 of 66 cases fail; build and trusted-inputs pass; the 9 run checks are not run) | build, trusted-inputs |
| l1 starter@s2 | fail | native-tests (51 of 66 cases fail; build and trusted-inputs pass; the 9 run checks are not run) | build, trusted-inputs |
| l1 starter@s3 | fail | native-tests (51 of 66 cases fail; build and trusted-inputs pass; the 9 run checks are not run) | build, trusted-inputs |
| l2 reference@s1 | pass | - | |
| l2 reference@s1-again | pass | - | |
| l2 reference@s2 | pass | - | |
| l2 starter@s1 | fail | native-tests (31 of 105 cases fail: planner and record; build and trusted-inputs pass; the 12 run checks are not run) | build, trusted-inputs |
| l2 starter@s2 | fail | native-tests (31 of 105 cases fail: planner and record; build and trusted-inputs pass; the 12 run checks are not run) | build, trusted-inputs |
| l2 starter@s3 | fail | native-tests (31 of 105 cases fail: planner and record; build and trusted-inputs pass; the 12 run checks are not run) | build, trusted-inputs |

The starter baseline is what each starter measures to pass at every seed: `build` and
`trusted-inputs` only. The run checks are written as not run when the host suite is red, so the
old cs09 baseline of `run-completes` and `bus-discipline` (and level 2 `commands-accepted`,
`safe-mode`, `energy-floor`) no longer applies. Expected Renode wall on the reference rows is
about 60 s at level 1 and 100 s at level 2 (cs09 final rows at seeds 1 and 2: 80 to 82 s level 1
whole rows, 99 to 121 s level 2 whole rows); the starter rows stop after the host suite in a few
seconds. Every reference row must also leave `bus.log` and `radio.log` equal between the two
seed 1 rows.
