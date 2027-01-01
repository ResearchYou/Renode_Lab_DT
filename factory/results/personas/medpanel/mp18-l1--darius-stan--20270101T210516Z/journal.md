# Journal of Darius Stan

## Block 1 (~min 40)
Wrote the five pure functions in mp_pure.c from the examples in problem.md (source: problem.md "The pure functions", E1, E2).
Expect: host tests green.
Result: all 21 sample cases passed on the first check. Had to squeeze one line because of the typing limit.
Feeling: confidence 4/5, frustration 1/5. Easy part is basically Python with types.
Next: wire up medpanel.c — read the plant and inputs, write both rows, sleep. Maybe take a hint on where to start.
BLOCK DONE

## Block 2 (~min 40 + run)
Wrote a basic medpanel.c loop: read pump, print RATE=60 and FLOW= on row 0 with S= 1, and alarm row using mp_alarm_true/mp_priority (source: problem.md "The display", "The conditions"). No encoder or push handling yet.
Expect: build, run-completes, status, alarm, priority green; encoder/step red.
Result: 11/17. build, host-tests, trusted-inputs, run-completes, status, alarm, priority all green. encoder red (rate 60 expected 100 at t=2000000), step red (step 1 expected 10 after push at t=1100000). Feels like my display part works, the knob is the hardware bit.
Feeling: confidence 3/5, frustration 2/5. 11 points already, not bad for a Saturday night.
Next: add push debounce and encoder decode with mp_decode_step.
BLOCK DONE

## Block 3 (~min 66)
Added mp_on_input callback to decode every encoder edge with mp_decode_step and adjust g_rate by d*g_step, clamped 10..250 (source: problem.md R1/R15, hint topics list, mp_pure.h). Push debounced in the 10 ms loop with mp_debounce_step, toggling step on accepted press (out==1). Bounce toggles back and forth on a line so the signed decode should cancel it.
Expect: encoder and step green, 17/17.
Result: 17/17, all 9 checks green on the first try after adding the knob. The bounce cancelling idea worked. Done!
Feeling: confidence 5/5, frustration 1/5. That was actually pretty fun once it was just reading edges and updating an int.
Next: done, maybe report back to the team.
BLOCK DONE

