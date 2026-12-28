# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md for the numbers/checks. It wants fusion.c only; control.c and health.c already there. It says calibrate, predict, range, baro. Started with calibration because the struct already has sums and counts (source: problem.md "fusion.c" and fusion.h).
Expect: calibrate tests pass, prediction/baro still red.
Feeling: confidence 3/5, frustration 2/5. C is weird but the formula is just mean minus 9.81.
Next: run check to see if it compiles.

## Block 1, check 1 (~min 26)
Result: compiles. 13 pass, 2 fail: prediction and barometer. Calibration checks are green.
Feeling: confidence 3/5, frustration 2/5. Good start, the compiler didn't yell.
Next: write predict, then the two update functions.
## Block 2, check 1 (~min 65)
Doing: wrote the Kalman predict and measurement helper, barometer update; range update left for next block because I hit the typing allowance.
Expect: prediction test green, baro test green (barometer alone is enough there).
Feeling: confidence 3/5, frustration 4/5. Too many lines to type, C is verbose.
Next: run check.
Result: 15/15 sample tests pass, including prediction and barometer.
Feeling: confidence 4/5, frustration 2/5. Sample tests green even without range update.
## Block 3, run 1 (~min 85)
Doing: added rangefinder update (50..4000 mm) and learning baro_offset from range when barometer on (source: problem.md fusion.c notes).
Expect: host suite still green, maybe some flight checks green on first twin run.
Feeling: confidence 3/5, frustration 2/5. Let's see what the simulator says.
Next: run-twin.
Result: 16/16 checks, 30/30 points on first twin run. Both flights pass, host suite 48/48.
Feeling: confidence 5/5, frustration 1/5. Surprised the Kalman thing worked first try; Python habits paid off for once.
BLOCK DONE

