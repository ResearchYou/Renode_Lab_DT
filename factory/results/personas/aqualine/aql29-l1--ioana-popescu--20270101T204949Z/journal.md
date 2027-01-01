# Journal of Ioana Popescu

## Block 1 (~min 0-34)
Read problem.md top to bottom, then control.c and the sample tests. I knew C structs and pointers, but the bit operations and the "interlock latch" wording took me a while. The starter has four empty functions; the TODO comments in control.c point to the right sections of problem.md.

Did: wrote control_level with a static pump_on state (below 1200 on, above 1800 off, invalid holds, overtemp off), interlock_turbidity with a latched storm and a 2 s calm timer, and interlock_storm(). I started writing alarms_update too but the terminal said I was over my 50-line typing allowance (67 typed lines), so I reverted alarms_update to the stub for the next block. Left control_chlorine as the stub too.
Expect: level and interlock sample tests pass, chlorine and alarms still fail.
Result: check says PASS test_control_level, PASS test_interlock_turbidity, and the chlorine and alarms tests fail as expected. Fixing nothing on those yet.
Feeling: confidence 2/5, frustration 3/5. The bit masks in alarms_update (like `(1u << 2)`) make me nervous; I keep re-checking strict > and < in the tests (800 vs 799, 2200 vs 2201).
Next: implement control_chlorine (PI with anti-windup) and alarms_update, then run check.

BLOCK DONE

## Block 2 (~min 34)
Did: added the chlorine PI with the 190 base dose, reset on invalid, anti-windup and clamping (source: problem.md "control_chlorine(out, in, now_us)"), and alarms_update with the sched bits kept and sched_alarm_changed on changes (source: problem.md "alarms_update(out, in)" and registers.h).
Expect: all native sample tests pass.
Result: check says all pass (test_control_level, test_control_chlorine_pi, test_control_chlorine_failsafe, test_interlock_turbidity, test_alarms_update).

## Block 2, next (~min 46)
Doing: first twin run of the complete controller.
Expect: most checks green, maybe timing or anti-windup issues.
Result: ALL 47/47 PASS on the first twin run! Everything passed: level-band, chlorine-band, turbidity-interlock, failsafe-dose, alarm-word, dose-antiwindup, level-hysteresis, all given checks. I could not believe it, I checked the report twice. Feeling: confidence 5/5, very relieved and happy. I understand the hysteresis, the PI anti-windup and the 2 s calm latch well enough now for the exam questions.
Next: session done, all checks pass.

BLOCK DONE

