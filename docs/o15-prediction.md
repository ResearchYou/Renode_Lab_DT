# o15 prediction: the eighteen graded rows after the class noise rule and the touchdown repair

Committed before the first `lab build` of o15, alone. Head of the worktree before this commit
is `9599c634` (the class noise rule's UnderDeck side and the study-tool move), after the
reference repair commit `486b5526`.

## What changed since o13

- `reference/firmware/src/health.c`: the final descent rate `DESCENT_LOW_VZ` is `-0.34f`
  (was `-0.35f`), set by an `#undef`/`#define` before `health_begin_flight` so every mutation
  and accepted patch context stays intact. Touchdown speed worst over the four drawn sets drops
  from 0.3759 to 0.3656 m/s (margin 24.8 % -> 26.9 %); failsafe landing share of the time to
  60 s rises from 0.6982 to 0.7052 (margin 30.2 % -> 29.5 %). No other native row moves, and
  every row keeps at least 25 % now that the three noise rows are class noise.
- Study tools and their tests moved from `trusted/tools/` to `tools/study/` (outside the
  copied `trusted/` tree); `trusted/hostfly/hostfly.c` gained the `NO_NOISE` switch. The
  graded files under `trusted/` are the same `evaluate.py`, `validate.py`, `flight_metrics.py`,
  `gen_resc.py`, `seed_pair.py` and `native/suite.py` as at o13. No limit, draw, statement,
  check in `validate.py` or EXPECTED changed.

## The eighteen rows

Same seeds and labels as o13: per level the reference at seeds 1, 1 (`-again`) and 2, the
starter at seeds 1, 2 and 3. The prediction is that every row keeps its o13 exit code and
failed checks: every reference row exits 0 and passes all checks; every starter row exits 1
and fails `native-tests`, with the 13 flight checks not run because the host suite is red.
The slower final descent keeps every reference flight check passing (touchdown speed,
fastest/slowest descent, landing deadline and bounce all stay inside their limits).

| Level | Label | Exit | Verdict | Failed checks |
|---:|---|---:|---|---|
| 1 | `reference@s1` | 0 | pass | - |
| 1 | `reference@s1-again` | 0 | pass | - |
| 1 | `reference@s2` | 0 | pass | - |
| 1 | `starter@s1` | 1 | fail | `native-tests` (13 not run) |
| 1 | `starter@s2` | 1 | fail | `native-tests` (13 not run) |
| 1 | `starter@s3` | 1 | fail | `native-tests` (13 not run) |
| 2 | `reference@s1` | 0 | pass | - |
| 2 | `reference@s1-again` | 0 | pass | - |
| 2 | `reference@s2` | 0 | pass | - |
| 2 | `starter@s1` | 1 | fail | `native-tests` (13 not run) |
| 2 | `starter@s2` | 1 | fail | `native-tests` (13 not run) |
| 2 | `starter@s3` | 1 | fail | `native-tests` (13 not run) |
| 3 | `reference@s1` | 0 | pass | - |
| 3 | `reference@s1-again` | 0 | pass | - |
| 3 | `reference@s2` | 0 | pass | - |
| 3 | `starter@s1` | 1 | fail | `native-tests` (13 not run) |
| 3 | `starter@s2` | 1 | fail | `native-tests` (13 not run) |
| 3 | `starter@s3` | 1 | fail | `native-tests` (13 not run) |

## Row values that move from the o13 images

The reference rows' `failsafe-landing` touchdown speed and landing share values will move
with the descent rate (predicted from the native four-set rows: touchdown speed about 0.36
of 0.5 m/s at its worst, margin about 27 %; landing share about 0.71 of 1.0, margin about
29 %). All other check values keep their o13 limits and pass; seconds and peak MiB are runtime
quantities and are predicted only as about 5 s more per reference row for the slightly longer
failsafe descent.
