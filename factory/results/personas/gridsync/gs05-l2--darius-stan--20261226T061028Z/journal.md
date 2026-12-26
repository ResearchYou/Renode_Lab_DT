# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, mostly the examples and the "where to start" list. It's C and I barely know it, but the logic parts look like sorting: compare fields smaller-is-better. Did bmca_compare and the masters table (16 slots, 2 s timeout) because section 7 says start there. Left filter/servo/quality for later.
Expect: build and basic tests, maybe acquire fails because filter is still level 1.
Feeling: confidence 2/5, tired but okay, frustration 1/5. Too much hardware text.
Next: run-twin and read the verdict.

Result: build PASS, trusted-inputs PASS. Native tests 88/115, first fails are filter-00..: "late messages must not move the offset by more than 300 ns", returned -1897. 12 sim checks not run because host suite failed. At least my master logic didn't show up in the errors.
Feeling: confidence 2/5, frustration 2/5. The judge stopped at the host tests so I got no twin data.
Next block: fix filter_offset with a minimum/history thing, plus asymmetry. Then servo_hold and quality_lost.
BLOCK DONE

## Block 2, run 2 (~min 32)
Did: filter_offset keeps last 8 (ms, sm), takes minima separately (waiting only makes a message bigger), subtracts asymmetry_ns. Return false until 8 samples. servo_hold returns integral_ppb; quality_lost returns HOLDOVER if locked.
Expect: filter host tests pass, full sim starts. Guessing min filter survives "at most 2 waited in 8".
Feeling: confidence 2/5, frustration 2/5. This is basically sliding window min, like I'd do in Python, just C arrays are annoying.
Next: run-twin and see which sim checks are red.

Result: host tests 115/115 PASS! Sim runs, 8/15 checks. Holds master, request rate, holdover, no-step pass. pmu1 offset swings around +/-8 us, LOCKED only at 34 s, accuracy/congestion fail. Log shows offset bounces +19us, -17us, rate jumps 20-80k ppb. Hint says "waiting only adds delay, what do most of the last few exchanges say?" My min-of-ms and min-of-sm is the bug: when the clock error moves, min picks the extreme of each direction and doubles the swing. Should take median of the individual offset estimates instead.
Feeling: confidence 3/5, frustration 2/5. Annoying but at least host is green and I can see the oscillation.
Next block: switch filter to median of last 8 offsets.
BLOCK DONE

## Block 3, run 3 (~min 53)
Did: filter now stores each offset estimate and returns the median of the last 8 (sort the 8, average middle two). Since at most 2 waits push positive and 2 push negative in 8, the middle ones should be clean.
Expect: offset stops swinging, accuracy and congestion go green, recovery works.
Feeling: confidence 3/5, frustration 1/5. This feels like an actual algorithm not guesswork.
Next: run-twin.

Result: median of 8 made it worse, all three never LOCKED, offset swings +/-50us, rate hits 200k ppb. Took hint 13: median of five is only two samples late, and the level 1 servo overshoots with the filter delay; use ~2/3 proportional and half integral gain.
Did: changed filter to median of 5 (middle element), KP 19/10, KI 1.
Expect: oscillation gone, LOCKED fast.
Feeling: confidence 3/5, frustration 1/5. Hint was very specific, cool.
Result: 31/31 PASS, 15/15 checks. All three LOCKED by 7.84 s, max error 0.307 us, best-master and holdover and recovery green. Done!
Feeling: confidence 5/5, frustration 0/5. Cool sim, mostly logic once the hints translate the hardware stuff.
BLOCK DONE