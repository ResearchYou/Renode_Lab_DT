# Journal of Sofia Martins

## Block 1 (~min 5)
Read problem.md and mp_pure.h carefully. Terms I had to look up: "quadrature", "detent" (four detents = 16 quarter steps, so 4 quarter steps per click), "trip threshold", "raw condition", "priority H/M/L". Undefined abbreviations I noted: uL (microliters, inferred), mmHg, mL/h (standard units). The terms table does define most things.

Maths I wrote out before coding:
- Decoder: clockwise states 0->2->3->1->0 = +1, reverse = -1, both bits changed = 0 (the table has one 0 on both-changed pairs: 0<->3 and 1<->2).
- Debounce: accept new value at now - first_seen >= 30000 us; "continuously" means if raw returns to the old value the timer restarts on the next change.
- Alarm: pressure >= 450, air >= 70, reservoir <= 30, battery <= 15.
- Priority: check 0,1,2,3 in order (occlusion, air, reservoir, battery), return first true, else -1.

Doing: wrote all five pure functions in firmware/src/mp_pure.c.
Expect: host tests all pass.
Next: run the host suite / check.

## Block 1, run 1 (~min 31)
Result: build green, but pure functions FAIL: decode table wrong on 4 hidden-style cases (decode-0-1, decode-1-3, decode-3-1, decode-3-2). I had put 0 for one-bit transitions I didn't list explicitly. Looking again at the Gray cycle 0->2->3->1->0: every one-bit change must be +1 or -1, only the diagonal both-bits changes (0<->3, 1<->2) are 0. I filled those rows backward.
Doing: fixed the 4 entries in the decode table.
Expect: host suite green next run.
Feeling: confidence 3/5, frustration 2/5; annoyed at my own table slip, the spec was clear.
Result: `check` (host suite) says 21 cases, 21 passed, 0 failed. Good.
Plan for next block: write mp_app in medpanel.c: read plant, build row 0 and row 1 with fixed-width 24-char buffers, debounce push and encoder polling every 10 ms with mp_sleep_us(10000), decode quarter steps with mp_decode_step, apply step and clamp 10..250. I will rewrite whole rows each loop so shorter text clears old characters.

## Block 2 (~min 33)
Doing: wrote mp_app in medpanel.c: 10 ms poll, decode A/B with mp_decode_step, rate += q*step clamped 10..250, debounce push with mp_debounce_step (30 ms contract) and toggle step 1<->10 only when debounced value is 1, read pump, compute active[4]/priority, format both rows at 24 chars and rewrite whole rows when anything changed.
Expect: run completes, encoder/step/status/alarm/priority all green.
Note on wording: the display column table says step at columns 20 to 21 as " 1" or "10"; my `%2d` gives " 1"/"10", and I appended two spaces after it to fill columns 22-23. For row 1 with no alarm the spec says `ALARM NONE` in columns 0 to 9 (10 chars), rest spaces.

## Block 2, run 2 (~min 36)
Result: first run of medpanel.c passed build, host-tests (238/238), run-completes, but R1/R15/R2 failed with "None" and alarm failed with "ALARM H OCCLUSION?".
Reading output/panel.log I saw the trailing "?" at the end of row 0 and after OCCLUSION. I realised my char buffers were 24 bytes and snprintf needs room for the terminating '\0', so the last character written to the display was a NUL (shown as ?); the check could not parse RATE=-either. Also the 24-char format fills exactly 24 columns, so the buffer must be 25. For row 1, snprintf into the space-padded row overwrote the space after the alarm word with '\0'; using a temporary 25-byte buffer and memcpy of strlen(t) keeps the padding as spaces.
Doing: fixed buffer sizes and row 1 formatting.
Result of run 3: all 9 checks pass, 17/17 points, verdict=pass. I also confirmed in panel.log that encoder bounce cancels out (+1,-1,... net one quarter step) and rate ends at the expected value.
Feeling: confidence 5/5, relief 5/5. The NUL-terminator detail was a C plumbing slip, not the protocol logic; I would have liked the statement to remind that snprintf needs n+1 bytes, but that is standard C.

BLOCK DONE

