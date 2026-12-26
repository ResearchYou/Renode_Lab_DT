# Journal of Sofia Martins

## Block 1, start (~min 0)
Doing: read problem.md, renode/README.md, pmu.c, exchange.c, filter.c, bmca.c, servo.c, quality.c, test_samples.c.
Notes on wording (I take it literally):
- Sections 4 and 11 refer to section 5 for ordering/addresses, but section 5 is "Which messages count"; the ordered comparison is actually in section 3? Section 3 is Announce and says "The better master: compare the fields in this order". So section 5 in bmca.c comment and section 11 in filter.c comment point to the wrong section. I use section 3.
- Undefined in the statement: BMCA (only the filename bmca.c), PTP (never expanded), grandmaster (only the field name), portIdentity (only "10 bytes"), servo (only the code). "ms, sm", ppb, quality values are defined.
- Section 2 "asymmetry = (time master to node - time node to master)/2"; section 4 says asymmetry_ns is exactly that already divided by 2. Good.
Math (write before coding):
- ms = dm + theta + wm, sm = dn - theta + wn, with dm, dn true cable times, theta = my clock - master, wm, wn >= 0 waiting (0 or 20..200 us, uncorrected).
- exchange_offset = (ms - sm)/2 = (dm - dn)/2 + theta + (wm - wn)/2 = asymmetry + theta + noise.
- Therefore theta = (ms - sm)/2 - asymmetry (section 11: sign is minus). Sample test: ms=10700, sm=6300, asym=1000 -> (4400)/2 - 1000 = 1200. Matches.
- Waiting is non-negative, so min over a window of ms and min over the same window of sm removes waits. At most 2 waits in any 8 messages of one direction, so window of 8 exchanges has clean samples in both directions.
- BMCA: lexicographic on priority1, clock_class, accuracy, variance, priority2, identity byte 0..7, smaller wins.
- Master timeout: Announces every 0.5 s, one lost -> next at 1.0 s, HOLDOVER no later than 2.5 s. Choose 2000 ms.
- servo_hold: integral_ppb accumulates offset/samples and has units ns/s = ppb = crystal error estimate; proportional term -offset*2.8 carries the noise of the last offset. So return integral_ppb, not last rate.
- quality_lost: if q->locked return HOLDOVER, else UNSYNC.
Plan this block: state.h tables for masters + bmca.c first.
Doing (min ~15): implemented bmca_compare (priority1, clock_class, accuracy, variance, priority2, identity bytes), masters table 16 entries with 2000 ms timeout, filter_offset with rolling 8-sample min of ms and min of sm minus asymmetry, servo_hold returns integral_ppb, quality_lost returns HOLDOVER if locked.
Expect: native sample tests pass (bmca clock class, asymmetry 1200, level1 tests); simulation acquire/accuracy etc. Maybe filter initial 8 samples false delays lock by ~1 s.
Result: host tests 115/115 PASS! Simulation: 10/31, 7/15 checks. Acquire late (pmu2 LOCKED 38.97 s), error 10 us at 15 s, thermal/congestion/best-master/recovery fail, holdover PASS 3.157 us. Firmware prints show offsets jumping +/-3..25 us and rate swinging +/-50,000 ppb in the first seconds, then settling near -16,000 ppb only around 29 s. pmu2 offset 10 us at 15 s, not LOCKED until 39 s. I think my filter waits 8 samples (1 s) before giving any offset; while it waits the crystal error (~16 ppm) makes the clock drift 16 us, then the servo gets a huge first offset and overshoots. Also pmu1 says LOCKED at 1.008 us once (threshold 800 ns < 1000 ns but close).
Feeling: confidence 3/5 (host side and holdover good), frustration 3/5 because the filter I thought was safe caused a big transient.
Next: make filter return an offset as soon as it has a sample (min of samples so far / last window), check if servo still swings due to window delay; if swings, shorten window and/or reduce gains. Check the 1.008 us LOCKED case (GOOD/BAD threshold).
## Block 2, run 2 (~min 44)
Doing: replaced min-of-ms/min-of-sm filter with median of last five per-sample offsets (source: hint 12: waiting only makes ms/sm larger, median of five; earlier min of ms and min of sm had a ramp bias because they came from different exchanges). Return the offset immediately while fewer than 5 samples (startup/recovery are not during congestion). Softened servo KP_X10 28 -> 19 (two thirds) and KI 2 -> 1 (half) (source: hint 13: median answers 2 samples late and old servo overshoots).
Expect: no 1 s open-loop drift at start, no ±3..10 us oscillation; acquire <15 s, error <1 us through thermal/congestion; recovery within 5 s at 65/75 s.
Result: PASS 31/31, 15/15 checks. First LOCKED 7.81 s, largest error 0.043 us quiet, 0.263 us thermal, 0.234 us congestion, 0.080 us best-master, holdover error 0.769 us, recovery 0.54 s, honest-quality 100% LOCKED with max error while LOCKED 0.782 us. Host tests 115/115.
Feeling: confidence 5/5, relief 5/5. The hints (median of five, softer servo) matched my equations.
Next: session done, write feedback.
BLOCK DONE