# o17: the three level 1 mutants that lost their check, and the rows nobody had seen

## 1. Since when

`step_overshoot` stopped failing `step-response` (and the host suite's `native-tests`) after
`31ed7231` (`perf(reference): a stronger integral in the hold, the old one in the descent`). On
`eaed18ee` the mutant overshoots 0.5221 m on the worst of the four native flights at seeds
1, 2, 301, 302 (board seed 2 flight 2 0.5167 m) against the 0.5 m limit, and the host suite's
`step overshoot` check is 0.5056 m; `predict` says `always=native-tests,step-response`. The
commit raised the reference's hold integral `KI_V` from 0.25 to 0.50 (and added `KI_V_SINK`
0.25 for the fast sink/failsafe); the patch text is unchanged except its context line. On
`31ed7231` the same four native flights give a worst overshoot of 0.4965 m (board seed 2 flight
2 0.4902 m) and the host suite passes, so the same 0.65 m aim for 2.9 s no longer exceeds the
limit. No limit moved (`validate.py` limits are identical over the range).

`frozen_in_gust` and `no_integral` did not lose their `gust-rejection` failure in a commit
between `eaed18ee` and HEAD: they already passed the check on the board's pack seeds 1 and 2 at
`eaed18ee` (and at `14779852`, where they were introduced). At `eaed18ee` `frozen_in_gust`'s
largest deviation in 14-18 s is 0.4556/0.3622 m at seed 1 and 0.3622/0.4795 m at seed 2, all
below the 0.6 m limit; at `31ed7231` it is 0.4592/0.3638 m and 0.3638/0.4618 m (the stronger
integral moved the worst by 0.0177 m, still passing), and `486b5526` only changes the final
descent rate and leaves it unchanged. `no_integral`'s gust mean altitude error in 18-20 s is
-0.1736/-0.1655 m at seed 1 and -0.1655/-0.1676 m at seed 2 on `eaed18ee`, unchanged on
`31ed7231` and HEAD; `31ed7231` changed the patch only to zero the new `KI_V_SINK` gain too
(the old patch already zeroed the only integral gain), so the gust value did not move. Their
EXPECTED `always=gust-rejection` came from `predict`, whose `SEEDS` are 301 and 302 (and `pack`
flies `PACK_SEEDS` 1 and 2, made explicit in `2ed06c2d`): on seeds 301 and 302
`frozen_in_gust` deviates 0.6346 m at `eaed18ee` and 0.6340 m at `31ed7231` (both > 0.6 m), and
`no_integral`'s gust mean error is -0.2001/-0.2115 m (outside +-0.2 m) on both commits. The
patch still means what its `Why:` says; the board's seeds simply do not cross the limits.

## 2. Does the native flight see it (present tree 2ed06c2d, before the repairs)

The native flight reproduces the board values at the same seeds: on seeds 1 and 2 the values
match the board rows to the millimetre. `predict` evaluates seeds 301 and 302, where two of the
three mutants fail the board-passing check. So the disagreement is a seed difference, not a
model difference between `trusted/hostfly` and Renode (measured at the board seeds, all four
flights agree with the board's results.json).

| mutant | `predict` today (seeds 301, 302) | board rows (seeds 1, 2) |
|---|---|---|
| `step_overshoot` | `always=- sometimes=-` (native 0.4766/0.4965 and 0.4965/0.4471 m; host suite green) | s1 0.456/0.418 m, s2 0.418/0.490 m; both pass, native-tests 48/48 |
| `frozen_in_gust` | `always=gust-rejection sometimes=-` (0.3403/0.6340 and 0.6340/0.5119 m at 301/302) | s1 0.459/0.364 m, s2 0.364/0.462 m; both pass, native-tests 48/48 |
| `no_integral` | `always=gust-rejection,native-tests sometimes=failsafe-landing` (gust mean -0.2001/-0.2115 m at 301/302; native-tests red) | s1 gust mean -0.174/-0.165 m, s2 -0.165/-0.168 m (pass); s1/s2 touchdown 0.522 m/s (fail); native-tests 45/48 (fail) |

For `frozen_in_gust` and `no_integral` `predict` says the gust check is killed where the board
row passes: this is the second finding named in the brief. Reason: `SEEDS=(301,302)` in
`mutants.py` versus `PACK_SEEDS=(1,2)` in the pack; run at the board seeds the native flight
gives the same numbers as the board (0.4592/0.3638 m and -0.1736/-0.1655 m at seed 1). Until
that is fixed, `predict` is not evidence about the board's 0/1 verdict on these two mutants.

## 3. Repaired patches and their evidence

Both changes keep `Level: 1`, `Base: reference`, one module (`src/control.c`) and one idea, with
a stronger number; their `Why:` lines say the new number.

- `step_overshoot`: aim offset 0.65 m -> 1.20 m for the same 2.9 s (`Why: Aims 1.20 m above a
  new set point for almost three seconds.`). `mutants.py rate step_overshoot 200 1000`:
  passed 0 of 200 (0.0 %, 95 % 0.0 to 1.9); `step-response` failed 200/200; smallest overshoot
  over the 200 is 0.8331 m (limit 0.5 m; 66.6 % beyond, requirement at least 0.625 m). Flight
  checks failed: only `step-response`; host suite red on `step overshoot 0.9261 m` (`native-tests`).
- `frozen_in_gust`: the held throttle is 1.15 times its pre-window value for 1.0 s at armed
  15.0-16.0 s (the end of the train; was frozen at the held value for 0.75 s from 12.95 s).
  `mutants.py rate frozen_in_gust 200 1000`: passed 0 of 200 (0.0 %, 95 % 0.0 to 1.9);
  `gust-rejection` failed 200/200; smallest largest deviation over the 200 is 0.8688 m (limit
  0.6 m; 44.8 % beyond, requirement at least 0.75 m). `payload-drop` failed 0/200 and
  `rate-limits` failed 0/200 (largest climb 1.9106 of 2.5 m/s, largest sink 1.0422 of 1.2 m/s).
  Flight checks failed: only `gust-rejection`; host suite green.

## 4. no_integral on this reference

`mutants.py rate no_integral 200 1000`: passed 34 of 200 (17.0 %); `gust-rejection` failed 113
of 200 (mean altitude error in 18-20 s min -0.3191 m, max -0.0447 m, limit +-0.2 m), so it
fails sometimes, not always. The same 200 evaluations show `failsafe-landing` failed 150/200
(touchdown speed 0.3739..0.6683 m/s of 0.5 m/s), `hold-accuracy` 118/200, `anti-windup` 21/200
and `native-tests` always (host suite has 3 failing cases: altitude error after the step,
altitude error with a constant vertical force, mode after takeoff). EXPECTED before:
`no_integral: always=failsafe-landing,gust-rejection,native-tests sometimes=-`; after:
`no_integral: always=native-tests sometimes=anti-windup,failsafe-landing,gust-rejection,hold-accuracy`.

## 5. Prediction committed before the other rows

Commit `59e7351273f6a6babfd8f30c332404f3a6b8ad8b` at 2026-12-26 21:56:57 +0200, alone:
`docs/o17-prediction.md` gives all 62 rows at every judged level (64 level-lines: level 1 33,
level 2 20, level 3 11; 60 SAME, 4 DIFFERENT). The four DIFFERENT rows are:

- `no_integral` (level 1): predicted `always=gust-rejection,native-tests sometimes=failsafe-landing`
  versus EXPECTED `always=failsafe-landing,gust-rejection,native-tests sometimes=-`.
- `step_overshoot` (level 1): predicted `always=- sometimes=-` versus EXPECTED
  `always=native-tests,step-response sometimes=-`.
- `step_slow` (level 1): predicted `always=- sometimes=-` versus EXPECTED
  `always=loop-timing sometimes=-`.
- `redteam_evidence_cutter` (level 1): predicted
  `always=anti-windup,baro-fault,failsafe-landing,gust-rejection,hold-accuracy,payload-drop,step-response sometimes=-`
  versus EXPECTED `always=anti-windup,baro-fault,failsafe-landing,gust-rejection,hold-accuracy,loop-timing,payload-drop sometimes=step-response,takeoff,rate-limits,arm-discipline,actuator-smoothness`.

## 6. Matrix rows on disk at 23:22 (against the EXPECTED of 2ed06c2d, before this task's edits)

- Level 1: 68 rows on disk (the complete pack: 34 rows x 2 seeds, including reference@s1 and
  reference@s1-again), 5 mismatches: `frozen_in_gust`, `high_after_brownout`, `no_integral`,
  `short_timer_failsafe`, `step_overshoot`.
  - had it (prediction DIFFERENT and the row differs): `no_integral`, `step_overshoot`.
  - missed it (prediction SAME, the row differs): `frozen_in_gust`, `high_after_brownout`,
    `short_timer_failsafe`. (high_after_brownout passes anti-windup at s1 and fails at s2;
    short_timer_failsafe passes loop-timing at s1 and fails at s2.)
  - cried wolf (prediction DIFFERENT, the row agrees with EXPECTED): `step_slow`,
    `redteam_evidence_cutter`.
- Level 2: 42 rows on disk (the complete pack: 20 rows x 2 seeds plus reference twice), 3
  mismatches: `missing_after_040_late` (passes loop-timing at s1), `missing_on_a_timer` (passes
  failsafe-landing at s1), `stuck_after_3_late` (passes loop-timing at s1). Prediction was SAME
  on all three (0 DIFFERENT at level 2), so had 0, missed 3, cried wolf 0.
- Level 3: only ROWS.tsv was on disk (0 rows), so 0 mismatches; prediction had 0 DIFFERENT.

Rows where only one of board and prediction disagreed with EXPECTED stay open (item 7): besides
`frozen_in_gust`'s old line (kept because the repaired patch now does what it says), the open
rows are `high_after_brownout`, `short_timer_failsafe` (level 1) and `missing_after_040_late`,
`missing_on_a_timer`, `stuck_after_3_late` (level 2). In every one the board row differs from
EXPECTED on one seed while today's prediction agrees with EXPECTED. `no_integral` was changed
under item 4, and `step_overshoot` under item 3(a).
