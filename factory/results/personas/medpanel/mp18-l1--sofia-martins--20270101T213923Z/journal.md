# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and renode/README.md carefully. Terms I did not know: quadrature, detent, contact bounce, debounce, raw condition, trip threshold. The statement defines all of them in the Terms table (source: problem.md "Terms"). It does not define "silence" and "ack" keys beyond `mp_input_read` bits 2 and 3; level 1 does not seem to use them, I will ignore them unless the statement mentions them later (it doesn't in the rules, only push for the step). Also "uL" = microlitre? It is the unit of the air field; not written out, but the trip value is 70 uL. And "STAMP", "BZ", "LAMP" in the log section are only explained partly (BZ/LAMP "come only with level 2"); console is not graded.

Math notes before coding:
- Quadrature states A + 2*B; clockwise cycle 0 -> 2 -> 3 -> 1 -> 0 gives +1; reverse gives -1; both lines changing at once gives 0 (source: problem.md "The pure functions" and E1).
- Debounce: raw must stay at the new value for 30 ms measured from the call that first saw the new value; accept at exactly 30000 us (source: problem.md E2 and mp_pure.h comments).
- Alarm truth: occlusion pressure >= 450; air >= 70; reservoir <= 30; battery <= 15 (source: problem.md "The conditions"). Priority order 0,1,2,3 (H, H, M, L), -1 if none (E4).
- Display rows are 24 chars, no NUL sent (problem.md "The display"); snprintf needs a 25-byte buffer.

Plan for this block: write the five pure functions in firmware/src/mp_pure.c and run `check` to see the host suite. Then next block write the panel loop.

Writing mp_pure.c now.

## Block 1, check (~min 12)
Doing: wrote all five pure functions: debounce with 30000 us window from first differing call, decode via 4x4 table, alarm comparisons, priority loop.
Expect: host sample suite green.
Result: 21 cases, 21 passed, 0 failed.
Feeling: confidence 5/5, frustration 1/5. The math part was clear once I wrote the transitions down. The table for decode took me a moment to get the sign right (I re-derived the clockwise cycle twice), but the sample cases confirmed it.
Next: block 2, write mp_app in medpanel.c: poll inputs and plant, debounce push, decode encoder, update rate with clamp, write both rows with snprintf(25-byte buffer) and send 24 bytes, sleep 10 ms.

## Block 2, before run 1 (~min 30)
Doing: wrote mp_app in medpanel.c. Loop sleeps 10 ms (source: problem.md "The rules" free design choices allow 5/10/20 ms polling). Reads inputs, decodes A/B with mp_decode_step each poll, applies d*step to rate clamped 10..250, debounces push with mp_debounce_step starting at 0 and toggles step only on accepted press (out==1), reads plant every loop, formats cheap rows with snprintf into 25-byte buffers and sends 24 characters. Row 1 uses mp_alarm_true + mp_priority and "%-24s" for NONE. Only rewrites a row when its text changed.
Expect: build, host-tests, run-completes, encoder, step, status, alarm, priority green — or at least a report telling me which fails.
Result: run 1 passed everything, 17/17 points, 9/9 checks. Encoder, step, status, alarm and priority all green on the first twin run.
Feeling: confidence 5/5, frustration 1/5. Relieved that the 10 ms polling was enough for the encoder; my worry about fast turns did not materialise in this run.
Next: nothing needed; write feedback.
Feedback notes: the statement is precise, but some terms are used before being defined (uL, detent vs quarter step is clear in the Terms table, silence/ack keys never explained for level 1, and the log tags BZ/LAMP/STAMP are only partly explained). The display column table and the E1-E4 examples helped a lot. My main language confusion was "at or past trip" phrased two different ways (trip threshold and "at or beyond"), which I had to re-read.

BLOCK DONE