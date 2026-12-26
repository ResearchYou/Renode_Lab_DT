# cg14: prediction of the four cluster rows

Written before the first row of the cg14 batches, at tree `7bdfc787` (items 1 to 6; one
statement/comment text commit, one test commit).  The images are
`renode-lab/coldgate:cg14-l1` (`LAB_LEVEL=1`) and `renode-lab/coldgate:cg14-l2`
(`LAB_LEVEL=2`), to be built with the same build arguments as cg12 from a clean `git archive`
of the commit of this prediction with `--revision`.  Rows are run with `--cpu 2 --mem 3Gi
--full-output`, one batch per level, ids `cg14-l1f` and `cg14-l2f`, output under
`~/lab-runs/cg14/l1f` and `~/lab-runs/cg14/l2f`.

Only statement text, starter and reference comments, `docs/cg14-numbers.md`,
`tests/test_statement.py` and this file changed since cg13; none is copied into the image
as behaviour (the Dockerfile copies `trusted/model`, `trusted/tools`, `given`,
`trusted/native`, `trusted/renode`, `trusted/node`, `levels`, `docker/scripts/entrypoint.sh`,
`renode/README.md`, `firmware` and `ide/problem`).  The four rows are the reference and
starter rows of the cg12 table (`~/lab-runs/cg12/l1/table.tsv` and
`~/lab-runs/cg12/l2/table.tsv`), which are the same rows as cg11 and cg12.

## Rows (predicted exit code, verdict and failing checks)

| level | label | tree | seed | pred exit | pred verdict | pred failing checks |
|---:|---|---|---:|---:|---|---|
| 1 | `reference@s1` | reference/level1 | 1 | 0 | pass | none |
| 1 | `starter@s1` | firmware (one-client starter, stubs) | 1 | 1 | fail | `native-tests` (the red host suite ends the run; build and trusted-inputs pass, the other checks not run) |
| 2 | `reference@s1` | reference/level2 | 1 | 0 | pass | none |
| 2 | `starter@s1` | levels/2/firmware (level 1 reference) | 1 | 1 | fail | `queue,broadcast,bad-requests` |

Expected seconds and peak memory from the cg12 rows: level 1 reference 118 s / 978 MiB,
starter 30 s / 1004 MiB; level 2 reference 148 s / 1041 MiB, starter 166 s / 985 MiB.
