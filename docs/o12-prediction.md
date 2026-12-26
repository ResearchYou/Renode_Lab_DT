# o12 prediction: reference and starter rows on the o12 images

Committed before the first `lab build` of o12. Head of the worktree is `1ba6a8b5`
(`1ba6a8b5b92c3d2fb583440fa58b4f1c4a5894c3`). No check, limit, draw or EXPECTED changes in o12;
the images differ from the o11 images only by the files that go into the image between
`e9067b3` and `1ba6a8b5`.

## Rows of item 3, per level

All three levels fly the same reference tree (`reference/firmware`) and the same checks and
limits; an image level only changes which module its starter opens and which two modules the
Dockerfile copies as given for the starter. The rows below are graded runs (no
`QUAD_FLY_ANYWAY`). Labels and seed variable follow o11 (`QUAD_SEED`, `<tree>@s<seed>`).

Numbers are taken from `~/lab-runs/o11/o11-l1-first/table.tsv` (reference rows at seeds 301 and
302 on image `o11-l1`, built from `e9067b3`, 56 s flights) and from `~/lab-runs/o11/o11-r3b`
and `o11-r3c` (graded starter rows on `o11-l2` and `o11-l3`, exit 1 after the red host suite,
13 checks not run, 25.97 s / 24.98 s, peak 669,224,960 / 665,366,528 bytes = 638 / 635 MiB;
`~/lab-runs/o11/EXPECTED.md` records the same for the level 1 starter `r3a`).

The o12 images carry 60 s flights instead of 56 s (`trusted/renode/QuadPlant.cs`,
`trusted/tools/evaluate.py`, `trusted/tools/validate.py`). The o11 reference row took 89-90 s
for two 56 s flights (33.6 s and 32.7 s of wall per flight in `reference@s301/results.json`);
four more virtual seconds per flight add about 5 s, so the expected reference wall is 94-96 s
and the peak about 1100-1150 MiB. The graded starter stops after the host suite before any
flight and should stay at the o11 starter numbers (about 25-26 s, about 635-640 MiB).

| Level | Label | Exit | Verdict | Failed checks | Wall s expected | Peak MiB expected | Source of the numbers |
|---:|---|---:|---|---|---:|---:|---|
| 1 | `reference@s1` | 0 | pass | - | 94-96 (o11: 89) | 1100-1150 (o11: 1088) | o11-l1-first `reference@s301` + 4 s per flight |
| 1 | `reference@s1-again` | 0 | pass | - | same as `reference@s1` | same | repeat of the same seed; evidence must equal `reference@s1` |
| 1 | `reference@s2` | 0 | pass | - | 95-97 (o11: 90) | 1100-1150 (o11: 1102) | o11-l1-first `reference@s302` + 4 s per flight |
| 1 | `starter@s1` | 1 | fail | `native-tests` (13 not run) | 25-27 | 635-645 | o11-r3b/r3c; o11 EXPECTED.md r3a same |
| 1 | `starter@s2` | 1 | fail | `native-tests` (13 not run) | 25-27 | 635-645 | same |
| 1 | `starter@s3` | 1 | fail | `native-tests` (13 not run) | 25-27 | 635-645 | same |
| 2 | `reference@s1` | 0 | pass | - | 94-96 | 1100-1150 | o11-l1 reference rows (same reference tree; no o11 l2 reference row) |
| 2 | `reference@s1-again` | 0 | pass | - | same as `reference@s1` | same | repeat of the same seed |
| 2 | `reference@s2` | 0 | pass | - | 95-97 | 1100-1150 | o11-l1 `reference@s302` |
| 2 | `starter@s1` | 1 | fail | `native-tests` (13 not run) | 25-27 | 635-645 | o11-r3b (l2 starter, seed 301) |
| 2 | `starter@s2` | 1 | fail | `native-tests` (13 not run) | 25-27 | 635-645 | o11-r3b/r3c |
| 2 | `starter@s3` | 1 | fail | `native-tests` (13 not run) | 25-27 | 635-645 | o11-r3b/r3c |
| 3 | `reference@s1` | 0 | pass | - | 94-96 | 1100-1150 | o11-l1 reference rows (same reference tree; no o11 l3 reference row) |
| 3 | `reference@s1-again` | 0 | pass | - | same as `reference@s1` | same | repeat of the same seed |
| 3 | `reference@s2` | 0 | pass | - | 95-97 | 1100-1150 | o11-l1 `reference@s302` |
| 3 | `starter@s1` | 1 | fail | `native-tests` (13 not run) | 25-27 | 635-645 | o11-r3c (l3 starter, seed 301) |
| 3 | `starter@s2` | 1 | fail | `native-tests` (13 not run) | 25-27 | 635-645 | o11-r3b/r3c |
| 3 | `starter@s3` | 1 | fail | `native-tests` (13 not run) | 25-27 | 635-645 | o11-r3b/r3c |

## The 15 changed files that go into the image (`git diff --stat e9067b3 1ba6a8b5`)

`reaches_image` of `factory/bin/lab_runs.py` (COPY sources not named by `.dockerignore`, the
Dockerfile and `.dockerignore`): 15 paths. One line each on whether it can move a row's
verdict, failed checks, wall seconds or peak MiB.

- `.dockerignore`: adds `accepted/` to the ignored paths; build-context only, cannot move a number in a run.
- `ide/problem/problem-l1.md`: statement text (56 -> 60 s, new fault windows and limits); copied to `/tmp/problem`, used only to install `problem_seed/problem.md`; cannot move a number.
- `ide/problem/problem-l2.md`: same, level 2 statement; cannot move a number.
- `ide/problem/problem-l3.md`: same, level 3 statement; cannot move a number.
- `ide/problem/problem.md`: same, unlevelled statement; cannot move a number.
- `reference/firmware/src/control.c`: `KI_V` 0.25 -> 0.50 and `KI_V_SINK` 0.25 below -0.5 m/s or in failsafe; moves the reference's hold, gust, payload and anti-windup errors and its speed margins, so it can move the failed-check list of mutants that depend on the integral and the margins numbers, not the reference verdict or wall/peak materially.
- `reference/firmware/src/health.c`: `DESCENT_HIGH_VZ` -0.45 -> -0.42; moves the reference's descent speed, landing time and touchdown margins; can move margins numbers, not verdict, wall or peak.
- `trusted/native/suite.py`: adds a host check `landing_other` and relaxes the stuck-repeat check from 4 to 4.9 samples; can move `native-tests` detail/count (the reference still passes 48/48) and host-suite seconds slightly; cannot move flight numbers.
- `trusted/renode/QuadPlant.cs`: flights 56 -> 60 s, fault windows 30.5-52 s and 32-52 s, slow barometer with bursts from 30 s, new `baro_slow` event; moves every flight metric, margin, virtual and wall time (about +4 s per flight) and peak MiB (longer logs), and can move flight check verdicts.
- `trusted/tools/check_plant.py`: updates drawn event ranges and the barometer rate/noise check for the slow window; helper only (not the run judge), cannot move a graded row number; tests only.
- `trusted/tools/evaluate.py`: `SECONDS` 56 -> 60; moves virtual time and wall seconds of every reference row (about +5 s over two flights), not verdict.
- `trusted/tools/flight_metrics.py`: missing-barometer fault detection is measured from the last sample instead of the fault time; moves the `baro-fault` detect delay and its margin, not wall or peak.
- `trusted/tools/margins.py`: renames the missing-barometer quantity and uses the 60 s deadline; tool only (not called by the run), cannot move a row; it changes the margins rows later.
- `trusted/tools/mutants.py`: adds `accepted/`, `rate`, and the repeat row to `prepare`; tool only for the matrix and tests, not called by the grader, cannot move a row.
- `trusted/tools/validate.py`: `FLIGHT_S` 60, `STUCK_DELAY_S` 0.300 -> 0.140, missing delay 0.800 -> window 0.390-0.670 s, and `run.matrix_only`; can move the `baro-fault` verdict and margins and the matrix-only record, not wall or peak.

No other changed path reaches the image (docs, statements source, scenario.yaml, redteam,
accepted, trusted/mutations, trusted/hostfly and trusted/tools/tests are not copied).