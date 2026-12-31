# Journal of Darius Stan

## Block 1, minute 0
Skimmed problem. It's a C firmware thing, two files. Found the examples table: E1 decode, E2 debounce, E3 display, E4 priority. The pure functions look like easy Python logic, I can do those first. `firmware/src/mp_pure.c` is all stubs. The 30ms debounce is just a timer: remember when raw changed, accept after 30000 us. Decode: only those four clockwise pairs give +1. Alarm is just >= / <=. Priority: first true in order 0,1,2,3.
Expect: host tests green after this.

## Block 1, check 1 (~min 31)
Result: 21 cases, 21 passed, 0 failed. Host tests all green on the first submit. That debounce timer and the decode table were exactly like the E1/E2 examples. Too many lines though (31 typed), already over the 20-line pace so this block costs 31 min. No twin run yet.
Feeling: confidence 4/5, frustration 1/5. Nice, this part is like Python.
Next: write `medpanel.c` main loop: read pump, show rows, sleep; then the encoder/push logic.

## Block 2, before run 1 (~min 31)
Doing: wrote `medpanel.c` main loop. Every 10 ms: read pump, read inputs, decode encoder with `mp_decode_step` and add `d * step` to rate clamped 10..250, debounce push with my `mp_debounce_step` and toggle step 1<->10 on press (out==1), fill active[4] with `mp_alarm_true`, pick with `mp_priority`, format both rows with snprintf and display them. (source: problem.md display table, E3, E4).
Expect: build and run-completes green, status/encoder/step/alarm/priority maybe green. I have no idea if the twin cares about the 10ms poll or bounce.
Feeling: confidence 3/5, frustration 2/5. Not sure about snprintf and the 24 spaces padding.
Next: run-twin.

## Block 2, run 1 result (~min 34)
Result: PASS 17/17, 9/9 checks, 222/222 host cases. encoder, step, status, alarm, priority, run-completes all green first twin run. The 10ms poll and my debounce on push worked; snprintf rows were accepted. Done in one shot. I think the examples in the statement basically gave away the whole thing, especially E1/E2/E4. The display column table was clear.
Feeling: confidence 5/5, frustration 1/5. Cool sim tho.
Next: done, write feedback.