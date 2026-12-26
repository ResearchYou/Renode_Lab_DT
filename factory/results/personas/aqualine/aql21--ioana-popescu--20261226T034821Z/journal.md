# Journal — Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom, then control.h, registers.h, actions.c, sched.h carefully because the starter is new to me. I recognised the structure from the C labs: inputs struct, outputs struct, static state. Wrote all four functions in control.c (level hysteresis with overtemp, PI with anti-windup, turbidity latch with 2 s reopen timer, alarm bits + plant state). Source for the formulas and thresholds: problem.md "Your task" sections and control.h constants. Expect: host tests mostly pass, maybe rounding edge cases. Feeling: anxiety 3/5, confidence 3/5. Result: I had typed too many lines (108, over the 76 allowance); check refused to start. I deleted the whole chlorine PI body back to the stub to get under the allowance (75 lines), which cost me time. check then showed modbus, control_level, interlock_turbidity, alarms_update all PASS; only the chlorine PI tests fail as expected since I reverted it. Feeling: annoyed at myself for typing too much in one block, but relieved the other three passed first try. Nu inteleg de ce am scris asa mult dintr-o data. Next block: write control_chlorine again, carefully and compactly, then run check and the twin.
BLOCK DONE

## Block 2, run 1 (~min 60)
Doing: re-added control_chlorine with the PI, reset of integrator on first valid call, anti-windup, clamp 0..400, 180 failsafe.
Expect: all native sample tests pass.
Result: check PASS all (modbus + all 5 control tests), 25 typed lines, 30 min block.
Feeling: confidence 4/5, much calmer. Next: run-twin to see the 30 checks.

## Block 2, run 1 result (~min 62)
Result: run-twin PASS everything — 47/47 points, 12 of 12 task checks, exit code 0 on the very first twin run!
Feeling: relief and disbelief 5/5 confidence. The host check helped catch syntax/rounding before spending a twin run. I understand the four functions and the thresholds now, though the PI anti-windup derivation was the hardest part and I mostly followed the pseudocode from problem.md.
Next: write feedback.json and end session.
BLOCK DONE