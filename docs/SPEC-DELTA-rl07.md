# SPEC delta rl07: checks that pass although their situation never happened

SPEC section 5: "A check that found none of its situations fails and says what was missing." The level 2 starter
(the level 1 reference) refuses the first cancel, so the route stays set, no train ever reaches T1 and the run ends at
the 120 s cap. Graded (`rl07-f`, seed 1) it scores **20 of 30**: failed are `run-completes`, `answers`, `cancel` and
`safety`; `points`, `aspect`, `lock`, `release`, `grant` and `debounce` pass.

In its `rail.log` there is no `TC sec=T1` line at all, yet `FLICKER sec=T1` appears (63.5 s, by the plan's fallback).
`yard.evaluate` counts every flicker as a judged situation of `debounce`, also on a circuit with no train and no route;
`release` is judged on the one route that failed (four `LOCKS` lines in the run). The specification's row
`release_whole_l2` does not show this, because that design moves its trains.

Repaired on 1 January 2027, after this step. `yard.evaluate` counts a flicker only on an occupied circuit, a drive only
when it had to end because its detection came, and a release only for a route that neither failed nor was cancelled. A
check left without its situation is then

- **failed**, when nothing else failed in the run;
- **not shown** beside a real failure (`yard.NotShown`): `grade.py` records it with labkit's `results.not_shown`
  (1.14.0). It earns nothing and does not look like a second fault.

With that judge the starter's recorded log scores **11 of 30**: `run-completes`, `answers`, `safety` and `cancel` fail;
`points`, `release` and `debounce` had nothing to judge. The 80 recorded reference runs still pass. Of 78 rows of the
host model (12 seeds a level) 68 keep their failed checks, ten lose one that had "failed" for a missing situation, none
gains one and every one still fails ([`tests/test_not_shown.py`](../tests/test_not_shown.py)).
