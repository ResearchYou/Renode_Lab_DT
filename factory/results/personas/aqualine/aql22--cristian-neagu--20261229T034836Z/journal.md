# Journal

## Block 1, start (min 0)
Sat down at 2am, pizza in one hand. Skimmed problem.md once, saw four stubs in control.c and all the numbers already in control.h. Plan: paste in hysteresis, latch, alarms and the PI exactly as written, hit check, then run-twin for the green checks.

## Block 1, before check
Typed all four functions in one go, copied thresholds and constants from control.h. Expect check passes then a twin run.

## Block 1, after check and run 1 (~min 38)
Doing: wrote control_level hysteresis + overtemp, chlorine PI with base-reset and anti-windup, turbidity latch with 2 s below-2.00 reopen timer, alarm word from sched bits plus conditions.
Result: check all pass; first twin run 47/47 points, every check green, 12/12 task checks.
Feeling: confidence 5/5, surprised it worked first try. The problem spec was very explicit.
Next: done.
BLOCK DONE