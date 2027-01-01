## Block 1, start (~min 0)
Skimmed the task and starter. Four stubs in control.c. Wrote all four straight from the spec: level hysteresis + overtemp, PI with clamp/anti-windup, turbidity latch with 2 s calm timer, alarm word from sched masks. Typing all four at once, running `check` first to catch compile/test errors, then one twin run.
Expect: check passes, maybe minor rounding issue.

## Block 1, check 1 (~min 32)
Did: wrote all four control functions; check initially over allowance so compacted lines.
Result: check passes all host tests (modbus, level, chlorine PI, failsafe, interlock, alarms).
Next: one twin run to see what the full plant says.

## Block 1, run 1 (~min 33)
Doing: ran the twin on the first try after host tests passed.
Result: 47 of 47 points, all 30 checks PASS including all 12 task checks. Done in one run. Nice.
Feeling: confidence 5/5, frustration 1/5. Task was clear and the starter did the hard bus stuff.
Next: none, session complete.

BLOCK DONE