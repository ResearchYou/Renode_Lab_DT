# gs07: prediction of the first rows of the two gs07 images

Written before the gs07 images are built and before any gs07 row runs, committed alone. The
changes from gs06 to gs07 are text, hints, margins and tests only: no firmware, starter,
trusted file, mutant or accepted patch changes. The two images are `renode-lab/gridsync:gs07-l1`
(`LEVEL=1`) and `renode-lab/gridsync:gs07-l2` (`LEVEL=2`), built from a clean `git archive` of
this branch's head with `--revision <commit>`. The rows use `--cpu 1 --mem 1300Mi --row-timeout 600`,
the cpu and memory gs06 used.

## Rows (predicted exit code, verdict and failing checks)

The prediction is the row of the gs06 table on the same tree, seed and switch:
`~/lab-runs/gs06/l1-batch/table.tsv` for level 1 and `~/lab-runs/gs06/l2-batch/table.tsv` for
level 2.

Level 1 image `gs07-l1` (eleven graded checks: build, native-tests, trusted-inputs,
run-completes and the seven level 1 run checks):

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/firmware-l1 | 1 | 0 | pass | none |
| starter@s1 | firmware | 1 | 1 | fail | native-tests (red host suite ends the run; build and trusted-inputs pass, the rest not run) |

Level 2 image `gs07-l2` (fifteen graded checks: the four above and the eleven level 2 run
checks):

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/firmware-l2 | 1 | 0 | pass | none |
| starter@s1 | levels/2/firmware | 1 | 1 | fail | native-tests (red host suite ends the run; build and trusted-inputs pass, the rest not run) |

Both batches are one pod each, with rows under `~/lab-runs/gs07/l1f` and `~/lab-runs/gs07/l2f`;
the gs06 rows took 62 s (level 1 reference@s1) and 30 s (starter@s1), 86 s and 30 s at level 2,
and the gs07 wall times are predicted to be in the same range.
