# Journal of Darius Stan

## Block 1 (~min 0-30)
Skimmed the problem. It's basically rounding formulas and a triangle shape, like Codeforces math. Wrote the five pure functions straight from the formulas in the table (source: problem.md "The pure functions").
Result: `check` says 24/24 passed on the first try. Nice, host-tests is green.
Feeling: confidence 3/5, frustration 1/5. Still no idea what a timer register is, but points are points.
Next: look at slidestage.c and figure out how to actually make pulses.
## Block 2 (~min 30)
Doing: wrote the timer interrupt in slidestage.c, pulses in ISR, sleep between steps, refuses out-of-range targets, 20 ms pause on reversal, answer with steps_to_um.
Expect: build ok, maybe some green checks; timer register addresses guessed from the spec/renode notes.
Result: 25 of 25 points, all 13 checks green on first submission. Host suite 114/114 too.
Feeling: confidence 5/5, frustration 1/5. Honestly surprised the guessed timer addresses worked.
Next: done, team gets full points.
BLOCK DONE