# Journal of Sofia Martins

## Block 1 (~min 0-20)
Read problem.md carefully. I wrote down the offset formula in my notes:
offset = (ms - sm)/2 - asymmetry, where ms = delay + asymmetry + offset and
sm = delay - asymmetry - offset. I checked the signs: if ms is 10700 and sm is
6300, (ms-sm)/2 = 2200 and with asymmetry 1000 the answer is 1200 (matches the
sample test comment: 1200 ns ahead).

Terms I had to look up in the glossary: PTP, correctionField (1/65536 ns),
portIdentity, grandmaster, BMCA, ppb/ppm, servo PI, late message, holdover.
Some wording I found ambiguous: "masters_announce: remember who announced what,
and when" does not say how many masters the table holds; I guessed 16 because
there are six contractor clocks plus primary and backup (8), with room to spare.
"One lost Announce is no reason to leave it" and "end the wait at 2.3 s or
earlier" - I chose a 2.2 s timeout for a master to count as gone.

I implemented bmca_compare (priority1, clock_class, accuracy, variance, priority2,
grandmaster identity, smaller is better) and the masters table with the 2.2 s
timeout in bmca.c, and added the filter/masters fields to state.h.

Check result: the BMCA sample test passes ("the smaller clock class wins" and
"in both directions" both ok). The asymmetry check fails with got 2200 want 1200
because filter_offset is still the level 1 placeholder.

Feeling: confidence 3/5, frustration 2/5. The maths is clear but I ran out of
this block's typing allowance before I could write the median filter and
servo_hold/quality_lost. I reverted filter.c, servo.c and quality.c to the
starter so the block stays inside the allowance; I will write them next block.

Next: write the median filter (separate medians for ms and sm, window 5, because
at most 2 of any 8 messages in one direction wait) with the asymmetry
subtraction, then servo_hold returning the learned integral rate and
quality_lost returning HOLDOVER when locked, UNSYNC otherwise.

BLOCK DONE

## Block 2, run 1 (~min 40-63)
Doing: implemented filter_offset as two separate medians (window N=5) for ms
and sm, then offset = (median(ms) - median(sm))/2 - asymmetry_ns (source:
problem.md section 2 sign rule and the "at most two of any eight messages of
one direction wait" fact: with window 5 at most 2 values are high, so the
middle value is good). Also implemented servo_hold returning integral_ppb (the
learned crystal error, not the last rate with the offset noise) and
quality_lost returning HOLDOVER if locked, UNSYNC otherwise, resetting good and
clearing holdover on the next real offset so LOCKED is not claimed too early.

Expect: sample tests pass; maybe servo oscillates because of the 2-sample
median lag (250 ms) with the level 1 gains (2.8/s, 2/s^2).

Result: check: 0 failed (asymmetry offset now 1200 as expected). run-twin:
ALL checks passed, 115/115 host cases, 15/15 checks, 31/31 points. Largest
error 0.172 us during warm-up, 0.289 us while LOCKED, HOLDOVER error 0.558 us,
recovery 2.79 s. The level 1 gains did not swing with the median filter.
Feeling: confidence 5/5, relief 5/5. It worked first try.
Next: session passed, write feedback.

BLOCK DONE