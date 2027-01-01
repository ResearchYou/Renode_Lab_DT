# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md. It's C. Only control.c is mine. No input/output examples, just a table of times and checks. Modes sound like a state machine, I can do that in Python logic. Nothing about PID really explained but "outer loop altitude error -> speed, inner loop speed error -> throttle" makes sense.
Plan: write modes + pulses + a simple cascade now, try the native sample tests (`check`). Goal: get anything green.
Feeling: tired, confidence 2/5.

## Block 1, check 1 (~min 40)
Did: wrote modes, cascade with PI-ish integral, saturated throttle and ramp. Had to squeeze lines because 45 > 40 allowance.
Result: check built clean and all 16 sample tests PASS. Cool, didn't expect that from first try.
Then submitted to run-twin to see real flights (still waiting on the verdict).
Feeling: confidence 4/5, surprised. The C syntax didn't bite me this time (compiler errors would've annoyed me).
Next: read the flight report and fix whatever red checks show up.

## Block 1, run 1 result (~min 54)
Result: 16/16 PASS, 30/30 points. Both flights landed ~52.6 s. I honestly thought I'd be debugging all night. The PI thing + clamp just worked. The report has tons of numbers, I mostly skimmed the green lines. "Cool sim tho."
Feeling: confidence 5/5, less tired. Done — first submit accepted, like a Codeforces one-shot.
Next: session passes, write feedback.

