# mp06 prediction (written before the first pod)

Written 2026-12-30 10:16 EET, before any `mp06-*` pod was issued. Not edited afterwards.

Predicted exit code, verdict and failed check ids of P1..P7 (`grade.py`). Failed ids list only
checks with `passed: false`; checks recorded `not run because ...` are listed separately.
Scores count `trusted-inputs` (weight 1, recorded by `Manifest.check`) beside SPEC section 5's
table (level 1 16 points, level 2 35 points).

| Row | What | Exit | Verdict | Failed ids | Not run / notes |
|---|---|---:|---|---|---|
| P1 | smoke, level 1, `MP_SEED=1` | 0 | pass | none | all 17/17 points; `host-tests` green, all 6 run checks green |
| P2 | smoke, level 2, `MP_SEED=1` | 0 | pass | none | all 36/36 points (35 + `trusted-inputs`); `host-tests` green, all 14 run checks green |
| P3a | untouched starter, level 1, seed 1 | 1 | fail | `host-tests` | build passes; `run-completes`, `encoder`, `step`, `status`, `alarm`, `priority` not run |
| P3b | untouched starter, level 1, `MP_RUN_ANYWAY=1`, seed 1 | 1 | fail | `host-tests`, `encoder`, `step`, `status`, `alarm`, `priority` | build passes, `run-completes` passes; run checks fail exactly the five `encoder step status alarm priority` |
| P3c | untouched starter, level 2, `MP_RUN_ANYWAY=1`, seed 1 | 1 | fail | `host-tests`, `encoder`, `step`, `status`, `onset`, `priority`, `hysteresis`, `spike`, `latch`, `ack`, `silence`, `resound`, `buzzer`, `lamp` | build passes, `run-completes` passes; run checks fail exactly the 13 other run checks |
| P4 | smoke with `WRONG_THRESHOLD_GT`, level 1, seed 1 | 1 | fail | `host-tests` | build passes; host suite fails the four equality-true boundary cases; simulation not run |
| P5 | smoke with `buzzer_steady`, level 2, seed 1 | 1 | fail | `buzzer` | build and host suite green; all other run checks pass; 34 of 36 points |
| P6 | P1 with `MP_WALL_LIMIT_S=3` | 3 | void | none (`run-completes` and the run checks not judged) | no check FAIL; void reason the Renode wall clock limit after about 3 s |
| P7 | participant whose `src/mp_pure.c` does not compile, level 1 | 1 | fail | `build` | build fails with the compiler's error line; `host-tests` and run checks not run |

Predictions for the host-suite calibration:

- Untouched starter: all 21 cases of the sample suite and all cases of the returned-value suite
  fail except the accidental passes (`decode` equal states return 0, pressure 449 / reservoir 31
  false, a 5 ms glitch stays 0, all-false priority -1).
- `WRONG_THRESHOLD_GT` fails `mp_alarm_true` at threshold (`450`, `70`, `30`, `15`) and passes
  threshold - 1 / + 1 / random values away from threshold.
- The four wrong files of `trusted/smoke/smoke/mp_pure.c` (`priority_lowest`,
  `WRONG_DECODE_REVERSED`, `WRONG_THRESHOLD_GT`, `WRONG_DEBOUNCE_NONE`) and a fifth that reads
  the air field for every condition each fail the returned-value suite over 20 draws each.
- `tests/test_suite.py` fails when one expected value is changed by hand; the failing assert
  and line will be quoted and the value restored.
- P1/P2 `plan.txt` are byte-equal to `~/lab-runs/mp04/m1m7a/output/output/l1s1-plain/plan.txt`
  and `l2s1-plain/plan.txt`; P1 `panel.log` md5 `b64a57033665...`, P2 `6b409831a2b0...`.

P1 processor seconds (predicted): `renode_cpu_seconds` **15.4 s** (range 14.5..17 s), from
`mp04-m1m7a` `l1s1-plain` user 13.21 + sys 2.16 = 15.37 s; wall about 8.7 s. The grader's total
pod time includes the SM32F4 build, host suite and Renode; Renode dominates the virtual run.