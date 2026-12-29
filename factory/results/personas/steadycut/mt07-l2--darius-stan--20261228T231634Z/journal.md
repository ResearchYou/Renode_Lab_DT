# Journal of Darius Stan

## Block 1, start (~min 0)
Read the statement quickly, mostly the examples and the stub functions. Looks like a Python-style task: two stubs in sc_pure.c to fill in, then the app part for the current limit and trips. Examples are clear for sc_limit_step and sc_stalled.
Plan: fill the two stubs, run the host check. Then look at the app.
Result: host check 23/23 green. Also added current limiter (ceiling + floor with the high-phase current), stall trip and invalid-Hall latch/restart. Too many lines this block (39), costs a lot of time.
Feeling: confident 3/5, annoyed at typing budget. Next: run the twin.
Result: 14/15 checks green, only overshoot fails (12.29% vs 8%). Peak current 8.998 A is too close to 9.0 A. Saw duty jump to 956 at the raised command because the limiter used the high-phase current only, and the integrator winds up while the limiter is clamping.
Feeling: annoyed, 2/5, so close. Next: fix the limiter to use the biggest phase current with the error sign, and stop the integrator winding up when clamped.
BLOCK DONE

## Block 2, (~min 39)
Doing: anti-windup in speed_law when the ceiling/floor clamps, and use max |phase current| with sign from the speed error for the limiter.
Expect: overshoot under 8% and lower peak current.
Result: run 2 fixed overshoot but peak current hit 9.94 A at the jam. Tried faster limiter steps (500) but that broke speed and hall-trip. Went back to slower steps (100/20) and added an over-current interrupt that drops the limiter bounds to 0. Run 4: all 15 checks green, 30/30.
Feeling: happy, 4/5. The over-current interrupt did the trick, the limiter alone was too slow at the jam. Time to go home.
BLOCK DONE