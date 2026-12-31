# Journal of Darius Stan

## Block 1, check 1 (~min 0-34)
Doing: wrote the five pure functions in mp_pure.c straight from the worked examples in problem.md (the decode table 0,2,3,1,0 from E1, the debounce 30000 us rule from E2, trip values from the conditions table).
Expect: host tests all green. Submitted via `check` instead of the twin, it's basically a local judge.
Result: 21 cases, 21 passed, 0 failed. First shot except I mixed up two hex entries in the decode switch and fixed it before submitting.
Feeling: confidence 4/5, frustration 1/5. This part is like Python, just uglier syntax. The hardware stuff in medpanel.c is the scary part.
Next: write mp_app in medpanel.c, display both rows, read pump and inputs, sleep. Go for run-completes and alarm/priority first, like the "Where to start" list says.
BLOCK DONE

## Block 2, run 1 (~min 34)
Doing: wrote mp_app. Loop reads pump, runs mp_alarm_true for all four conditions and mp_priority, prints row 0 (RATE/FLOW/S) and row 1 (alarm name or ALARM NONE), then sleeps 10 ms. No encoder or push handling yet, rate fixed at 60, step 1.
Expect: build, host-tests, run-completes, status, alarm, priority green; encoder and step red.
Result: see run-twin.
Feeling: nervous about the display format, 24 columns counting spaces is annoying.
Result: 11/17, all green except encoder and step. Build, host-tests, run-completes, status, alarm, priority pass. Exactly what I expected.
Feeling: confidence 4/5, frustration 1/5. Display columns counted right.
Next: add encoder decode and push debounce. Use mp_decode_step every 10 ms poll; bounce should cancel out in the state table, dual-change returns 0. Push via mp_debounce_step with mp_now_us.
BLOCK DONE

## Block 3, run 2 (~min 60)
Doing: added encoder decode from mp_decode_step each poll (rate += delta*step clamped 10..250) and push debounce with mp_debounce_step; on accepted press toggles step 1<->10. Used mp_now_us for the debounce clock.
Expect: encoder and step go green, all 17 points.
Feeling: this is the "hardware" bit I was avoiding, but it's just reading a byte and calling a function. Not bad.
Result: 17/17, all checks green. Encoder and step both passed.
Feeling: confidence 5/5, frustration 0/5. Cool simulator, honestly less scary than the wall of text made it look. Two twin runs and three blocks.
Next: done. Maybe write feedback if asked.
BLOCK DONE

