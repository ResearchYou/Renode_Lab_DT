# Journal of Ioana Popescu

## Block 1, start (min 0)
Read problem.md once top to bottom and the two headers. I start with the five pure functions in mp_pure.c as "Where to start" says, because host tests do not need the twin.
Plan: debounce with 30 ms window from first different raw call, decode table from E1, thresholds from the condition table, priority scanning 0..3.
Feeling: confidence 3/5, anxiety 2/5. The bit state A+2*B is clear, debounce struct fields are a bit confusing (raw vs stable).

## Block 1, check 1 (min ~27)
Did: wrote all five pure functions in mp_pure.c. For debounce I update raw/since when raw changes and accept when raw != stable and now - since >= 30000. Decode uses the four +1 transitions from E1 and the reverse four -1, both-lines-changed returns 0. Alarm thresholds 450/70/<=30/<=15. Priority first true index.
Result: check shows 21 cases, 21 passed, 0 failed. host-tests should be green, but I typed 34 lines so this block cost 27.2 min. I did not get to medpanel.c yet.
Feeling: confidence 4/5, happy the pure part works first try.
Next: write mp_app: read pump, show both rows, debounce push and decode encoder, sleep 10 ms.
BLOCK DONE

## Block 2, before run 1 (min 27)
Did: wrote medpanel.c. Loop every 10 ms, reads inputs and pump, decodes A/B against previous state with mp_decode_step and applies d*step clamped 10..250. Push debounced with mp_debounce_step; on accepted 1 toggles step 1<->10. Builds row0 with snprintf, row1 with "HHML"[prio] and names, writes row when it changed (buffers 25 for NUL). I copied the mp_priority loop and table format from the statement examples E3/E4.
Expect: build and host-tests green, run-completes green, status/alarm/priority mostly green, encoder and step possibly green. Worried about polling missing a fast bounce or the push debounce timing because I call it with the loop's now.
Feeling: confidence 3/5, nervous before first twin run.

## Block 2, after run 1 (min ~65)
Result: 9/9 checks pass, 17/17 points, verdict pass. host 224/224. All checks green on the first twin run. I was surprised the 10 ms poll with the debounced push worked cleanly; the full quadrature table let bounce cancel itself and the 30 ms push window did not double-toggle.
Feeling: confidence 5/5, relief. Polite feedback would be 4/5: the statement is long but the "Where to start" steps and E1-E4 tables made it clear. The word "bounce not counted" on R1 confused me at first before the free design choice said full table without debounce is allowed.
Next: session passed, nothing more to do.
BLOCK DONE