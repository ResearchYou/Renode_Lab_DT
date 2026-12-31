# Journal of Ioana Popescu

## Block 1 (~min 0)
Read problem.md from top to bottom, then looked at control.c, control.h, registers.h, actions.c and test_control.c. The starter already handles the Modbus bus; I only need the four functions in control.c. I copied the constants from control.h and followed the formulas in problem.md directly.
Wrote all four functions in one go: level hysteresis with overtemp reset, chlorine PI with anti-windup and fail-safe reset, turbidity latch with 2 s calm timer, alarm bits + plant state + sched_alarm_changed.
Expect: host tests pass. I did not run anything yet; typing all four functions at once is maybe more than I normally type, I will check `typing-left` next.
Feeling: confidence 3/5, a bit nervous about the PI anti-windup and rounding.
Next: run `check` (host tests).
Result: typing-left said the whole four-function version was 114 lines, way over the 50 allowance — the first `check` refused to start. I reverted the chlorine and alarm parts to stubs and kept only `control_level`; check then ran 14 typed lines, level test PASS. Then I added the turbidity interlock too; total 38 lines this block, check shows interlock PASS, chlorine and alarms still fail as expected.
Feeling: confidence 3/5, a little annoyed at myself for writing everything at once and losing the code, but the two functions pass. The harness said this block costs 30.4 minutes because I went over the 25-line pace.
Next: in the next block write `alarms_update` first (it depends on the storm latch), then `control_chlorine`.

BLOCK DONE

## Block 2 (~min 30)
Doing: added `alarms_update` — kept sched bits 0/5/6 via sched_alarms() & ALARM_SCHED_MASK, ORed bits 1-5 from the readings and storm_latched, called sched_alarm_changed() only when the word changes, set state 2/3/1.
Expect: test_alarms_update passes; chlorine test still fails.
Next: run check.
Result: check shows level, interlock and alarms all PASS; only chlorine still fails (4 cases). 31 typed lines this block, 24.8 minutes.
Feeling: confidence 4/5, mostly relieved the alarm bits and sched_alarm_changed check passed first try.
Next: block 3 write the chlorine PI function.

BLOCK DONE

## Block 3 (~min 55)
Doing: wrote `control_chlorine` from the pseudo-code in problem.md: fail-safe 180 and reset flag on invalid; first valid sets integral 190, dt 0; otherwise dt from now_us; anti-windup holds integral when output would exceed 400 (error>0) or go below 0 (error<0); clamp integral and output; round with +0.5.
Expect: chlorine PI and fail-safe tests pass, all host tests green.
Next: run check.
Result: check says test_control: all pass, 37 typed lines this block (29.6 min). Ran the twin: 47/47 points, all 12 checks beyond starter PASS. Everything worked first twin run — level band, chlorine band (89%, settled exactly 80), dose response 27, anti-windup 36, failsafe/F16 both within tolerance, interlock, alarms all green.
Feeling: confidence 5/5, very happy and a bit surprised it passed first try. The only stressful part was the typing allowance (first block I lost my code because I wrote all four functions at once).
Next: all done; write feedback.

BLOCK DONE