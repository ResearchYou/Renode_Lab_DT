# vg10: prediction of the rows of the three batches

Written before the first row of the vg10 batches and committed alone. The images are
`renode-lab/vangate:vg10-l1` (`VG_LEVEL=1`), `renode-lab/vangate:vg10-l2` (`VG_LEVEL=2`) and
`renode-lab/vangate:vg10-l3` (`VG_LEVEL=3`), built from a clean `git archive` of this branch's
head with `--revision`; rows run with `--cpu 1 --mem 1250Mi --row-timeout 900 --full-output`,
one batch of three rows per level, at most two batches at once, packs under
`~/lab-runs/vg10/packs/full-l{1,2,3}`, rows under `~/lab-runs/vg10/rows/rows-l{1,2,3}.tsv`,
output under `~/lab-runs/vg10/`.

The task changes the statement, the hint files, the Dockerfile's statement rendering and the
statement tests only: the reference firmware, starters, checks, limits, draws and mutants are
unchanged from vg09. The rows are therefore predicted to be the vg09 rows for the pair and
graded starter recipes.

## Rows (predicted exit code, verdict and failing checks)

| level | label | tree | seed | pred exit | pred verdict | pred failing checks |
|---:|---|---|---:|---:|---|---|
| 1 | `reference@s101` | `base` (level 1 reference) | 101 | 0 | pass | none |
| 1 | `reference@s101-again` | `base` (level 1 reference) | 101 | 0 | pass | none |
| 1 | `starter@drawn` | `base=base overlay=overlay/starter` (graded starter) | drawn | 1 | fail | `native-tests` (red host suite ends the run; build and trusted-inputs pass, the rest not run) |
| 2 | `reference@s101` | `base` (level 2 reference) | 101 | 0 | pass | none |
| 2 | `reference@s101-again` | `base` (level 2 reference) | 101 | 0 | pass | none |
| 2 | `starter@drawn` | `base=base overlay=overlay/starter` (graded starter) | drawn | 1 | fail | `native-tests` (red host suite ends the run; build and trusted-inputs pass, the rest not run) |
| 3 | `reference@s101` | `base` (level 3 reference) | 101 | 0 | pass | none |
| 3 | `reference@s101-again` | `base` (level 3 reference) | 101 | 0 | pass | none |
| 3 | `starter@drawn` | `base=base overlay=overlay/starter` (graded starter) | drawn | 1 | fail | `native-tests` (red host suite ends the run; build and trusted-inputs pass, the rest not run) |

## Pairs, evidence and wall time

- `reference@s101` and `reference@s101-again` of each level are predicted to leave the six
  `scenario.yaml` evidence files `cmp`-equal: `logs/n0.log`, `logs/n1.log`, `logs/n3.log`,
  `logs/n4.log`, `logs/gw_pt.log` and `logs/gw_body.log` (same image, same seed, serial
  execution set in the grader's script).
- Predicted wall time: reference rows 120 to 160 s each, starter rows 25 to 45 s; a batch of
  three rows fits in one pod. Level 1 and level 2 start together, then level 3.
- The rendered statements read from the three images are predicted to equal the statements
  rendered from the tree at the same head by `docker/scripts/render_statement.py`.
