# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom once. The four stubs in control.c are clear enough: pump hysteresis with overtemp stop, chlorine PI, turbidity latch, alarm word. I'll write level, interlock, alarms, then chlorine, like the "Where to start" list says. I remember hysteresis from the lecture, PI is just integrator + Kp*error, I'll copy the formulas from problem.md exactly.
Feeling: confidence 3/5, a bit nervous about float rounding and anti-windup.
Next: edit control.c and run the host check.

## Block 1, check 01
Doing: wrote control_level (hysteresis + overtemp stop), interlock_turbidity (4.00 NTU latch, 2 s below 2.00 release), alarms_update (alarm bits, state, sched_alarm_changed). Started control_chlorine but ran over the typing allowance (109 lines!), so I deleted the chlorine body to fit and left the 180 fail-safe stub for next block. (source: problem.md sections for each function)
Result: check says 70 typed lines, costs 55 min as it stands. test_modbus passes, level/interlock/alarms smoke tests pass, chlorine fails as expected since it's still a stub.
Feeling: confidence 3/5, a bit annoyed I typed too much at once; frustration 2/5.
Next: write control_chlorine carefully and run check, then twin.
BLOCK DONE

## Block 2, check 02 (~min 86)
Doing: filled control_chlorine from problem.md R6-R11: fail-safe 180 when invalid, reset integrator to 190 and dt=0 on first valid after invalid, error = (80 - cl)/100, Kp=8, Ki=12, anti-windup only skip adding when the dose would pass 0 or 400 in the error direction, clamp and round with +0.5.
Result: all tests pass (test_modbus + all four control smoke tests). 39 typed lines, 30.8 min this block.
Feeling: confidence 3.5/5, glad the rounding test 192/194 matched. Still unsure about exact anti-windup wording.
Next: run the twin.

## Block 2, twin run 01 (~min 88)
Doing: ran the twin after all host tests passed (source: problem.md "Where to start").
Expect: hopefully most checks pass; worried about alarm timing and anti-windup.
Result: 47 of 47 points, all 12 task checks pass: level-band 1017..1864 mm, chlorine 89% in band and 79.0 at 21-24.5 s, dose-antiwindup 36 mL/h, turbidity valve closes 31 ms after 4.00 NTU and reopens 2.15 s after the analyzer answers, failsafe resets 192/183/176 match the formula. I think I'm done!
Feeling: confidence 5/5, relief; frustration 1/5.
Next: maybe write feedback at the end.
BLOCK DONE