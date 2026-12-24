# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the starter. Looked up every abbreviation in the glossary: VFD, HMI, PLC, RS-485, coil, holding register, clearwell, RTU, PDU, NTU, EMI, SCADA, FC, T3.5, SPLIT. Note: "latch", "hysteresis" and "anti-windup" are explained in the text but not listed in the glossary.
Equations written down before coding:
- level: pump_on = true if level_valid && level < 1200; false if level > 1800; overtemp (pump_valid && fault == 3) forces false and clears the hysteresis state.
- PI: error = (80 - cl_x100) / 100.0; integral starts 190; integral_new = integral + 12*error*dt; anti-windup discards integral_new if saturated outside 0..400; while cl_valid is false integral=180 and dose=180, first valid call after resets integral to 190 with dt=0.
- turbidity: close if turb > 400; reopen if turb < 200 continuously for 2e6 us; invalid restarts the timer and holds the latch.
- alarms: (sched_alarms() & mask bits 0,5,6) | bit1 storm/>400 | bit2 >2200 | bit3 <800 | bit4 cl outside 50..100 when valid | bit5 motor_fault != 0; state 2 storm, 3 !cl_valid, else 1.
Feeling: confidence 3/5, frustration 2/5 (worried about C bit masks and the exact anti-windup wording).
Next: write control.c and run `check`.

## Block 1, after check (~min 47)
Doing: implemented all four functions (level hysteresis with overtemp clearing the latch, PI with anti-windup and 180 mL/h fail-safe, turbidity 2 s timer, alarms/state with sched bits kept). First attempt had 150 changed lines (over the 90 allowance), then 99, then I restored the original comments and tightened the code to 70 changed lines.
Result: `check` passed all tests: test_modbus, control_level, control_chlorine_pi, control_chlorine_failsafe, interlock_turbidity, alarms_update.
Feeling: confidence 4/5, frustration 2/5 — the anti-windup sentence ("keep the previous integrator") was hard to read at first, but the pseudo-code made it clear. The typing allowance counting was a bit surprising (moving code around changed the count).
Next: run the twin (`run-twin`) in the next block to see the full 30 s plant checks.
BLOCK DONE

## Block 2, before run 1 (~min 47)
Doing: no code changes this block yet; running `run-twin` on the passing sample-test implementation.
Expect: all 27 checks pass, or some edge case in the 30 s plant run shows a bug.
Feeling: confidence 4/5, nervous 2/5.
Result: all 27 checks PASS (43/43 points). chlorine-band 89% in band, settled mean 78.5 x100; dose-response rise 22 mL/h; alarm-word 40/40 samples match.
Feeling: confidence 5/5, relief 5/5 — it worked on the first twin run.
Next: nothing left; write feedback if asked.
BLOCK DONE