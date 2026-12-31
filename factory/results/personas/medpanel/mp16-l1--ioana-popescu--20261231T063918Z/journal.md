# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem statement top to bottom, then opened the starter files.
Doing: wrote the five pure functions in src/mp_pure.c (source: problem.md "The pure functions" and E1/E2/E4).
Expect: host suite green.
Feeling: confidence 3/5, nervous. The debounce timing needs care at the exact 30000 us edge.
Next: run check (host tests).
Result: check passed all 21 host cases. Good, pure functions are done.
Feeling: confidence 4/5, relieved. Still unsure about the encoder polling.
Next block: write medpanel.c (display, alarm, debounce push, decode encoder).

## Block 2, before run (~min 26)
Doing: wrote medpanel.c. Loop every 10 ms with mp_sleep_us(10000), reads pump and inputs, formats row 0 (RATE/FLOW/S) and row 1 (ALARM ...), debounces push with mp_debounce_step, decodes encoder with mp_decode_step and clamps rate 10..250 (source: problem.md "The display", "The rules", "Free design choices").
Expect: build, host-tests, run-completes, status, alarm, priority green; maybe encoder/step issues from polling bounce.
Feeling: confidence 3/5. Not sure polling every 10 ms catches all encoder edges during bounce.
Next: run-twin.
Result: all checks passed, 17/17 points (9/9 checks). Encoder, step, status, alarm, priority all green.
Feeling: confidence 5/5, very happy it worked on the first full run. The 10 ms poll was enough.
Next: lab finished.
BLOCK DONE

