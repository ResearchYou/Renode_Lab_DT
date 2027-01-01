# SPEC delta rl07: checks that pass although their situation never happened

SPEC section 5: "A check that found none of its situations fails and says what was missing." The level 2 starter
(the level 1 reference) refuses the first cancel, so the route stays set, no train ever reaches T1 and the run ends at
the 120 s cap. Graded (`rl07-f`, seed 1) it scores **20 of 30**: failed are `run-completes`, `answers`, `cancel` and
`safety`; `points`, `aspect`, `lock`, `release`, `grant` and `debounce` pass.

In its `rail.log` there is no `TC sec=T1` line at all, yet `FLICKER sec=T1` appears (63.5 s, by the plan's fallback).
`yard.evaluate` counts every flicker as a judged situation of `debounce`, also on a circuit with no train and no route;
`release` is judged on the one route that failed (four `LOCKS` lines in the run). The specification's row
`release_whole_l2` does not show this, because that design moves its trains.

Not changed here (the judge is not in this step's files). A level 2 starter worth 20 of 30 is for the reviewer to
weigh; possible repairs are to count a flicker only over a held section under a train, and to fail the checks of
situations after a run that never reached them.
