# Journal of Darius Stan

## Block 2, run 1 (~min 29)
Result: 12/16 checks green, 22/30! Takeoff, climb, hold, gust, buoy, brownout all pass. Failures: stick-baro flight 2 sinks only -0.101 m/s after fault then dives at 6.5 m/s and lands hard; loop-timing 96%; throttle too twitchy (variation ~7 vs limit 3.5).
Diagnosis: in flight 2 the stuck baro is 1.58 m off and it pulls my estimate down in the ~0.09 s before health switches it off. After that only accel runs above 4 m, so the wrong velocity stays and the drone climbs while my filter thinks it's sinking. Fix: reject baro samples with big innovation (>1 m), and make the filter less twitchy (q 0.03 -> 0.002) for the throttle variation.
Expect: stuck barometer ignored, failsafe actually descends, throttle smoother. If q too small the climb may lag.
Feeling: confidence 3/5, frustration 3/5. Annoying, so close.

Block 2, run 2 (~min 29)
Result: 16/16 checks, 30/30 points, PASS! Both flights land in time (~46 s and ~51 s), fault detected in 0.092 s / 0.500 s, touchdown 0.36 m/s, throttle variation ~3.0.
Feeling: confidence 5/5, frustration 1/5. Of course it was the stuck baro value corrupting the estimate before health switched it off. Gating >1 m fixed it. The simulator is actually kinda cool.
Next: done, write feedback.

BLOCK DONE

## Block 1, start (~min 0)
Looked at problem.md mostly at the table and the checks. It's C, ugh. fusion.c is empty, control.c and health.c already there. I know Python, not pointers, so I'll just fill the four fusion functions like the comments say: calibration (average the samples), predict (a = acc - 9.81 - bias), then a Kalman-ish correction for baro and range. Test says it checks bias and p0 first, then 1 m/s2 for 1 s -> 0.5 m, then barometer pulling to 2 m.
Wrote a two-state Kalman filter in fusion.c. Expect compiler errors since I never wrote C with structs like this; will run check.
Feeling: confidence 2/5, frustration 2/5. Tired already, mostly guessing the C syntax.
Typing-left said 28 lines, ouch, so I squashed the code onto fewer lines to fit the block.
Result: check refused to compile: misleading indentation after `if(!baro_enabled)return;`. Classic. Fixed that and also noticed I reused z after changing it in the range correction.
Next: run check again. Let's hope warnings in this lab are strict.
Feeling: confidence 2/5, frustration 3/5. One compiler error down.
Result: check green, 15/15 pass! The filter pulls to the barometer in the test. Cool, didn't expect that on the first real compile.
Feeling: confidence 4/5, frustration 1/5. Now the actual flights are the question (stuck baro, missing baro).
Next block: run-twin.

BLOCK DONE

