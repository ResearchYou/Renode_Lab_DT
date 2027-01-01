# rl07: prediction, written before the first pod (01 January 2027 15:10)

Made before any C of the references exists. The failed checks of the starters come from the rules and from
the host model: `silent` for level 1, and `yard.Fw` at level 1 flown on a level 2 plan (seeds 1..3) for level 2.

## Starters

| Starter at its level | Failed run checks | Why |
|---|---|---|
| `start1`, level 1 | answers points aspect lock release grant safety | nothing answers, drives or lights; as the SPEC's row `silent`; `run-completes` passes (the bench gives up) |
| `start2`, level 2 | answers cancel safety run-completes | it refuses every cancel, so the first route with nobody in the approach is held for good: A never passes SW and the plan's fallbacks run into the 120 s cap |

Level 2 differs from the SPEC's row `release_whole_l2` (answers cancel grant release safety): that row has
cancel and the 1 s debounce. The level 1 reference has neither, and because no train gets to move,
`release`, `grant`, `points`, `aspect`, `lock` and `debounce` find nothing wrong.

Graded: `start1` fails `host-tests` and no run check is run (2/24). `start2` passes `host-tests`; the grader
writes the one row `run-completes` for a capped run, so about 3/30. Both references pass: 24/24 and 30/30.

## Typed lines (guess)

Level 1 about 190 (pure 35, the rest `raillock.c`); level 2 about 85 more. Both under 250.

## Smallest margin (guess)

Level 1: about 40 %, the `failed` answer against its 6.1 s end or the run's 120 s cap.
Level 2: about 35 %, the run's cap (seeds 1..40 end near 78 s at the worst).
The other windows 45 % or more, every 100 ms limit about 90 %.
