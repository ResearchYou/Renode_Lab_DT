# Journal of Sofia Martins

## Block 1, start (min 0)
Reading problem.md and the firmware before typing anything. Notes:

- Terms I had to look up in the glossary: PTP, correctionField (units 1/65536 ns, divide and truncate), ppb/ppm, portIdentity vs clock identity, grandmaster, BMCA, cable asymmetry, rate error. Undefined in the statement: what the *values* of priority1, clock class, accuracy and variance mean (only the ordering is given), and what "2 s each" exactly means for the six contractor clocks (all six at once for 2 s, or one every 2 s? grammar says six clocks, 2 s each, between 31 and 43 s = 12 s total, so probably one after another; I will not depend on it).
- Ambiguity noted: "quality LOCKED: error below 1 us" — true error or offset from master? I only see offset from my master. I will treat it as offset from the followed master (masters are assumed right; the backup is right to 200 ns).
- Equations from section 2 and glossary:
  ms = delay + A + offset + w_ms, sm = delay - A - offset + w_sm, w >= 0 (wait).
  offset = (ms - sm)/2 - A. Check sample: ms 10700, sm 6300, A 1000 -> (4400)/2 - 1000 = 1200 ns. Good.
  If I ignore A, error is +A; if I add A, error is 2A wrong sign. So subtract.
- Waiting can only make ms or sm larger (20..200 us), so raw offset jumps +w/2 or -w/2. At most 2 of any 8 messages of a direction wait. A median of a window is the stated reference idea.
- BMCA order: priority1, clock class, accuracy, variance, priority2, grandmaster identity (bytewise, smaller better). Port identity is 10 bytes; the master is followed by msg->source (portIdentity), not the 8-byte grandmaster identity.
- Master loss: Announce every 0.5 s, one lost -> next 1.0 s after previous; HOLDOVER must appear <= 2.5 s after last. So timeout between 1.0 s and 2.5 s, e.g. 2.0 s.

Plan for this block (from section 7): step 1, make `bmca_compare`, `masters_announce`, `masters_best` work. I will write the fields down first (done), then edit state.h and bmca.c, then run `check` (the native sample tests) to see if the compare test passes.

## Block 1, before run 1 (~min 35)
Typed state.h master table and bmca.c: ordered comparison (priority1, class, accuracy, variance, priority2, identity bytes), announce table keyed by portIdentity with last time, 2.0 s timeout (one lost Announce at 0.5 s interval gives 1.0 s gap; HOLDOVER must be by 2.5 s). `check` says there is no quick check in this lab, so I have to use `run-twin`. Typing was 53 lines this block (slower than 30, the harness says this block costs 35.3 minutes).
Expect: build passes, native-tests maybe still fails on the filter asymmetry case (filter is still level 1), compare tests should pass.
Feeling: confidence 3/5; the BMCA order is clear, I am less sure the timeout is the exact number the host test wants.

## Block 1, after run 1 (~min 38)
Result: build PASS, trusted-inputs PASS, native-tests FAIL 88/115. The failures shown are filter-00..04 (late messages must not move it): expected usable=0 or offset -4537 within 300 ns, got 1, -992. My compare and masters code must be in the 88 right ones (no failure names announced/compare/bmca), but hold/lost are probably still failing because they are TODO.
Feeling: confidence 3/5, frustrated a bit by the report showing only the first five failing lines; I know the filter is the next big piece and the asymmetry part is clear, the late part I still have to think through.
Next block: design `filter_offset` carefully with the wait model, then servo_hold and quality_lost.

## Block 2, before edits (~min 35)
I asked hint 12 because the host failure expected `usable=0 or offset -4537 within 300 ns` and I was not sure how big the window should be. Hint 12: waiting only makes `ms` or `sm` larger; smallest delay of the last few exchanges is the true one; average is always wrong; with two of eight messages waiting, among five offsets sort them and the middle one is surely right.
So: window of the last 5 raw offsets, median (sorted index 2), subtract asymmetry as `(ms - sm)/2 - asymmetry`. While fewer than 5 samples: return false (no offset to give), which also matches the host expectation "usable=0 or ...". That costs 5 exchanges of settling after every step/reset: about 0.6 s at 8 samples/s.
`servo_hold`: return the learned integral (`s->integral_ppb`), not the last commanded rate, because the problem says the last rate also contains the answer to the last offset noise; the integral is the crystal error. Freeze it while in holdover.
`quality_lost`: if the clock had locked, report HOLDOVER (2) and reset `good` so it must relock honestly; if never locked, UNSYNC. I need a `holdover` flag in struct quality for repeated calls.

Feeling: confidence 4/5 now about the filter, still unsure whether 5-sample lag will make the servo swing (hint 13 says it might). I will watch the simulation after the host suite passes.

## Block 2, before run 2 (~min 56)
Changed filter.c (5-sample median, asymmetry subtracted), servo.c (`servo_hold` returns integral), quality.c (HOLDOVER only if was locked), state.h fields.
Expect: host native-tests should pass now; if it does, the 85 s simulation will run and show where the servo/quality stand.
Feeling: confidence 3/5; nervous about the simulation with the level-1 gains and the new 0.6 s filter delay.

## Block 2, after run 2 (~min 60)
Result: EVERYTHING PASSED. host 115/115, simulation 15/15 checks, 31/31 points, verdict pass. Acquire 7.05 s; quiet max error 0.090 us; thermal max 0.213 us; congestion 0.213 us; LOCKED honest max error 0.319 us and 100% locked from 15 s; rate error max 1.84 ppm; holdover max error 0.503 us; recovery slowest 2.19 s; every Delay_Req to the best master.
I was surprised the level-1 PI gains did not swing with the 5-sample median in place; max rate error 1.84 ppm means the integral was still learning only early, and later it was well inside. HOLDOVER stayed below 8 us (0.503 us) over the 20 s, which confirms that returning the integral rather than the last commanded rate was the right reading of "the last rate also contains the noise of the last offset".
Feeling: confidence 5/5, relief, actually satisfied that the math worked. No more code needed.
Next: session passed, write feedback.json.

BLOCK DONE

