# cs13: prediction for the twelve reference and starter rows

Written before the cs13 images are built and the rows are run. The statement replacements and
the two new statement tests changed only `ide/problem/problem.md`,
`levels/2/problem/problem.md`, `docs/STATEMENT-NOTES.md` and `tests/test_statement.py`; no
file under `firmware/`, `reference/`, `accepted/`, `trusted/` or `levels/2/firmware` changed
(`git diff --stat 8aa5a9b4 HEAD` over those trees is empty). The image contents are therefore
identical to cs12, so no verdict, exit code or failed check can move.

These are the cs12 rows (`~/lab-runs/cs12/l1f/table.tsv`, `~/lab-runs/cs12/l2f/table.tsv`),
which ran with `--cpu 1`. cs12's own projection was 70 s at level 1 and 120 s at level 2, and
the measured one-CPU times were 105-107 s and 197-232 s. The cs13 rows run with
`--cpu 2 --mem 2200Mi`; we expect the same verdict, exit and failed checks, and wall times
close to the one-CPU values (2 CPUs mainly shorten the Renode startup and host-suite parts,
so we predict roughly 70-100 s at level 1 and 150-210 s at level 2; memory about 0.6-0.9 GiB).

| Level | Label | Exit | Verdict | Failed checks | cs12 wall s | cs13 predicted wall s |
|---:|---|---:|---|---|---:|---|
| 1 | reference@s1 | 0 | pass | - | 105 | 70-100 |
| 1 | reference@s1-again | 0 | pass | - | 107 | 70-100 |
| 1 | reference@s2 | 0 | pass | - | 107 | 70-100 |
| 1 | starter@s1 | 1 | fail | native-tests | 32 | 20-35 |
| 1 | starter@s2 | 1 | fail | native-tests | 31 | 20-35 |
| 1 | starter@s3 | 1 | fail | native-tests | 32 | 20-35 |
| 2 | reference@s1 | 0 | pass | - | 210 | 150-210 |
| 2 | reference@s1-again | 0 | pass | - | 197 | 150-210 |
| 2 | reference@s2 | 0 | pass | - | 232 | 150-210 |
| 2 | starter@s1 | 1 | fail | native-tests | 37 | 25-40 |
| 2 | starter@s2 | 1 | fail | native-tests | 36 | 25-40 |
| 2 | starter@s3 | 1 | fail | native-tests | 36 | 25-40 |

The heights and margins do not depend on the statements: the reference rows should stay
`pass` with the same margins as cs12 (no margin moves more than 2 points), and the starter rows
stay `fail` on `native-tests` because a red host suite ends the run before the bench.
