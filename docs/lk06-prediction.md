# lk06 prediction (MeterLink reference, starters, typed lines), written before any pod

Written before the first lk06 pod; not edited afterwards. lk06 is build step 3 of SPEC
section 8: the C reference at both levels, the level 2 starter, the typed-line count, and the
R0 host-suite level filter.

Known before the pods: plain smoke passes every check at both levels on seeds 1..10 and
50001..50003 (`lk02`, `lk04`), and its flown logs at l1s1/l2s1 have the measurements below.
The level 1 reference has R1..R7 only (the two L2 pure functions keep the stub bodies); the
level 2 starter is the level 1 reference plus `TODO(level 2)` comments, so its host suite is
red only on `ml_may_send` and `ml_acked`, and it flies at level 2 as a single-frame sender.

## P1..P5

| Pod | What | Predicted exit | Predicted verdict | Predicted failed check ids |
|---|---|---:|---|---|
| P1 | `grade.py`, level 1 reference, level 1, `ML_SEED` 1, 2, 3 | 0 each | pass each | none |
| P2 | `grade.py`, level 2 reference, level 2, `ML_SEED` 1, 2, 3 | 0 each | pass each | none |
| P3a | `grade.py`, level 2 starter, level 2, `ML_SEED=1` | 1 | fail | `host-tests` (build passes; simulation not flown) |
| P3b | same with `ML_RUN_ANYWAY=1` | 1 | fail | `host-tests` only among level 1 checks; level 2 checks failing: `long`, `frame-size`, `window-used`, `not-ready`, `retransmit`, `once`, `idle-end` (`window-limit` passes: one frame in flight at a time) |
| P4 | `run_cluster.sh`, l1 reference L1 seeds 1..40 and l2 reference L2 seeds 1..40, each judged with `judge.py` | judge 0 each | pass | none: 40/40 and 40/40 |
| P5 | `host_suite.sh`, stubs / l1 reference / l2 reference at `-DLEVEL=1` and `-DLEVEL=2` | 1,0,0 / 1,1,0 | — | count lines: stubs L1 `3 cases: 0 passed, 3 failed`; stubs L2 `5 cases: 0 passed, 5 failed`; l1 ref L1 `3 cases: 3 passed, 0 failed`; l1 ref L2 `5 cases: 3 passed, 2 failed`; l2 ref L1 `3 cases: 3 passed, 0 failed`; l2 ref L2 `5 cases: 5 passed, 0 failed` |

The calibrations (smoke through the P4 script at L1 s1 and L2 s1) are predicted `cmp` equal
to lk02's `l1s1-plain` and `l2s1-plain` `reader.log`, as in lk03/lk05.

## Typed lines (difflib non-blank lines of the two reference files not in the starter's)

| Level | Starter | Predicted lines | SPEC estimate (with 20 %) | Cap |
|---|---:|---:|---:|---:|
| 1 | `firmware/src` (stubs) | 214 | about 220 | 250 |
| 2 | `levels/2/firmware/src` | 96 | about 110 | 250 |

Prediction is that both levels are under 250; if level 1 is over, the reference is not trimmed
and the number is reported (SPEC section 1 remedy is the reviewer's decision).

## Margins table, expected reference value on the twin

Values are microseconds; the SPEC's model value is in parentheses. Twin expectations are the
plain smoke's measured values at l1s1/l2s1 (`lk02-matrixA2`) plus the tick-sized shift the C
timer adds.

| Quantity (limit) | SPEC model reference | Expected twin reference |
|---|---:|---:|
| first byte of an owed answer (100000) | 16 | 25..40 |
| window filled (25000) | 16 | 0..400 (all frames sent in one burst) |
| first frame after `ready` (100000) | 16 | 40..80 |
| sent again, least (150000) | 199501 | 200500..200900 |
| sent again, most (350000) | 200000 | 200900..201500 |
| last frame into a silence, most (2800000) | 1800016 | 1808000..1815000 |
| silence survived, longest drawn (1400000) | 2000000 | 2000000 (the 2 s idle timer) |

All margins are expected at least 25 %. The differences from the model are the harness tick
(500 us) and the UART/scheduler delay; they are the direction that keeps every timed limit far.