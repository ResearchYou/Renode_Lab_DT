# Journal of Darius Stan

## Block 1, start (~min 0)
Read the problem and looked at the examples in test_control.c. The rules in problem.md are pretty clear for once: hysteresis, PI with the formula, valve latch, alarm bits. Wrote all four functions in control.c (source: problem.md "Your task" and test_control.c samples). I'm treating `check` like a submit button before wasting a twin run.
Expect: host tests pass, maybe some silly C error.
Result: first `check` refused, 42 typed lines vs 40 allowance. Squeezed two lines together and it compiled. All tests PASS on the first try: test_modbus, level, chlorine PI, failsafe, interlock, alarms. Feels nice, like a Codeforces AC. But typing maxed the block so the twin run waits for the next block.
Feeling: confidence 5/5, frustration 0/5, a bit tired.
Next: run the twin and read the report.

BLOCK DONE

## Block 2, run 1 (~min 41)
Doing: host tests are green, submitting to the twin for the first time.
Expect: mostly green, maybe a timing or alarm detail red.
Result: 47 of 47 points, all 30 checks PASS on the first twin run. Even the timing and anti-windup ones. The fence post at exactly 4.00 NTU and the 2 s reopen timer worked.
Feeling: confidence 5/5, frustration 0/5. Cool sim, honestly. Mostly read the spec like a problem statement and typed the formulas straight in.
Next: nothing left to fix. Done.

BLOCK DONE

