# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md and starter. Four stubs in control.c, all logic is spelled out. I'll write all four straight away copying the formulas, then run host tests before wasting a twin run. No patience for the intro, jump to the functions.

## Block 1, before check (~min 8)
Doing: wrote control_level hysteresis + overtemp stop, chlorine PI with 190 base and anti-windup, turbidity latch with 2 s calm timer, alarm word/state combining sched bits.
Expect: host tests pass.
Result: level, chlorine PI/failsafe, interlock host tests all PASS. alarms_update still stub (I reverted it when I went over the typing allowance). 11 alarm failures.
Feeling: confidence 4/5, frustration 2/5. Typing limit caught me off guard, wasted a bit there.
Next: put alarms_update back (sched bits OR my alarm/state logic), re-check, then twin run.

## Block 2, before run 1 (~min 34)
Doing: put alarms_update back with sched bits, bit1-5 logic and state; host tests all pass.
Expect: first twin run mostly green, maybe a timing edge.
Result: first twin run all green, 47/47 points, 12/12 checks. Every check passed including timing, anti-windup and interlock.
Feeling: confidence 5/5, frustration 1/5. Nice, one and done. The typing allowance warning was the only annoying bit.
Next: done, collect the points.

BLOCK DONE