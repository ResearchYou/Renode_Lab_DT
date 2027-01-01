# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem once top to bottom. A bit overwhelmed by all the terms (rotor, ramp, trapezoid, deadline). "Where to start" says write the five pure functions first, so that is what I did: copied the rounding formulas straight from the table (source: problem.md "The pure functions"), used sqrt from math.h for the shape and interval. I expect some rounding may be off at the edges.
Typed about 44 lines, slightly over the 25 pace — noted.

## Block 1, check (~min 10)
Doing: run `check` on the host sample suite for the pure functions.
Expect: all green if my formulas are right.
Result: 24 cases, 24 passed! The formulas from the table worked first time, even the interval ones with sqrt. Surprised and relieved.
Feeling: confidence 3/5, frustration 1/5. The pure part is done but the next part (timer, pins, motion) looks much harder.
Next: Block 2, write the timer setup and the move logic in slidestage.c.
BLOCK DONE

## Block 2, start (~min 24)
Doing: asked myself how to make a timer, but the rules say a thread that waits for each step is accepted (source: problem.md R15 and "The timer"), so I avoided registers. Wrote ss_start to enable x, and ss_move: refuse outside +/-25000 um, convert target to steps, return done if already there, else compute shape with ss_move_shape, wait intervals with ss_interval_us and toggle STEP high/low with ss_pin_step. Put in the 20 ms pause on a reversal using last_step_us. Keep ENABLE high the whole time.
Expect: build passes; maybe timing or lost-step issues on first try.

## Block 2, run 1 (~min 35)
Running the twin for the first time.
Result: build passed, host tests 114/114, and all 12 checks green, 23/23 points on the first run! I could not believe it — I was sure the busy-wait timing would lose steps. The reversal pause and the `wait_t` from the last pulse did their job.
Feeling: confidence 5/5, frustration 1/5. Very relieved, finished in about 40 minutes instead of two hours.
Next: nothing left, the lab passed. Maybe check the report once more.
BLOCK DONE