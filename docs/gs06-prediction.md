# gs06: prediction of the rows of the two batches

Written before the first row of the gs06 batches and committed alone. The images are
`renode-lab/gridsync:gs06-l1` (`LEVEL=1`) and `renode-lab/gridsync:gs06-l2` (`LEVEL=2`), built
from this branch's head from a clean `git archive` with `--revision`; rows run with
`--cpu 1 --mem 1300Mi --row-timeout 600`, packs under `~/lab-scratch/gs06/pack-l1` and
`pack-l2`, output under `~/lab-runs/gs06/`.

## Rows (predicted exit code, verdict and failing checks)

Level 1 image `gs06-l1` (eleven graded checks: build, native-tests, trusted-inputs,
run-completes and the seven level 1 run checks):

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/firmware-l1 | 1 | 0 | pass | none |
| reference@s1-again | reference/firmware-l1 | 1 | 0 | pass | none |
| reference@s12 | reference/firmware-l1 | 12 | 0 | pass | none |
| reference_asym@s1 | reference/firmware-l1 with the two-line `gc_cable_asymmetry_ns` change | 1 | 0 | pass | none (level 1's cable is symmetric: the register and the host stub both return 0) |
| starter@s1 | firmware | 1 | 1 | fail | native-tests (red host suite ends the run; build and trusted-inputs pass, the rest not run) |

Level 2 image `gs06-l2` (fifteen graded checks: the four above and the eleven level 2 run
checks):

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/firmware-l2 | 1 | 0 | pass | none |
| reference@s1-again | reference/firmware-l2 | 1 | 0 | pass | none |
| reference@s12 | reference/firmware-l2 | 12 | 0 | pass | none |
| starter@s1 | levels/2/firmware | 1 | 1 | fail | native-tests (red host suite ends the run; build and trusted-inputs pass, the rest not run) |

## Pairs, evidence and wall time

- `reference@s1` and `reference@s1-again` of each batch are predicted to leave
  `pmu*/truth.csv` and `pmu*/events.log` `cmp`-equal: same image, same seed, serial execution
  (`emulation SetGlobalSerialExecution true` in the grader's script).
- Predicted wall time: level 1 reference rows 70 to 120 s each, level 2 reference rows 80 to
  140 s each; starter rows 20 to 45 s (it ends after the red host suite). Both batches fit in
  one pod each, started together: at most two batches at once.
- After the rows, `tests/margins.py --runs` reads the three reference results of each level and
  writes `docs/margins.json` with `image` naming `gs06-l1` and `gs06-l2`; the margins are
  predicted to equal the gs05 margins of seeds 11, 12 and the 11 margin seeds, or move by at
  most 1 percentage point.
