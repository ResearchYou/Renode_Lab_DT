## Block 1, start (min 0)
Skimmed the starter code first, then the problem statement's "Your task" section. Four stubs in control.c. Straightforward: hysteresis with statics, PI with anti-windup exactly as pseudocode, latch with 2 s calm timer, alarm word ORed with sched bits. Wrote the whole file in one pass (my usual style). No Zephyr APIs needed here, which is good because I have never used Zephyr.

Checked the edge cases against the tests: 2200/800/0.50/1.00 boundaries strict, sched_alarm_changed only on change, pump stays off after overtemp until below 1200 again. Now running the native check.

## Block 1, check 1
Result: all sample tests pass first try, frame tests still pass.
Feeling: confidence 5/5. The control logic is plain C, not Zephyr, so nothing to fight.
Next: run the twin.

## Block 1, run 1
Result: 47/47 points, 12/12 new checks pass first run. Every check green, including anti-windup, failsafe, interlock-invalid and the alarm word.
Feeling: confidence 5/5, maybe a bit disappointed it was this easy — expected Zephyr devicetree/west pain but none of that showed up; the starter hides it all. Tooling around the twin is slow (147 s wall per run) and the editing constraints are unusual compared to Keil/CubeIDE, but the build/run report is clear enough.
Next: done, nothing left to change.

BLOCK DONE