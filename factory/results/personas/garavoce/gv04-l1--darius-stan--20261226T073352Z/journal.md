# Journal of Darius Stan

## Block 1, before run 1 (~min 10)
Skimmed problem.md for examples: there aren't any input/output examples, just a table of checks. Okay.
Read the starter files. The twin is like an online judge: write something, submit, read verdict.
Did q15_sat (clamp) and the FIR sum. Coeffs are q15 so I divide by 32768 at the end and round, and I keep the last 62 inputs in struct fir so the next block can use them.
Notch and engine still TODO for now; let's see what the judge says about the first pieces.
Feeling: confidence 2/5, tired but it's like a Codeforces submit.

## Block 1, after run 1 (~min 24)
Result: build green, trusted-inputs green. Host tests: 75/95, all the FIR and q15 cases passed, the only reds are the notch tests (still a no-op). Report prints exact values like 2983.28 so the notch is judged against decimals.
Feeling: confidence 3/5, nice, the hard filter sum passed first try. Notch looks scary with decimals and feedback.
Next block: write the notch with a whole-number fixed point, keep plenty of bits for coefficients and y.
BLOCK DONE

## Block 2, before run 2 (~min 28)
Doing: notch_block with integers only. Coeffs scaled by 2^24, x and y kept in 2^16 fixed point, int64 for the sum. Remember x1,x2 and the scaled y1,y2 between blocks (source: problem.md section 4 says filter remembers and feedback matters).
Expect: notch host tests go green, or at least get close (within 4).
Feeling: confidence 3/5, nervous about the decimal coefficients and overflow.

## Block 2, after run 2 (~min 34)
Result: 92/95. All the normal tests pass, only the "beyond 16 bits" ones are off by about 4.1 steps (e.g. 43117 vs 43121.09). So the rounding of the y that goes back into the filter is too coarse when numbers are big.
Next: keep 4 more bits of y (2^20 instead of 2^16), same coefficients. I only have to change the one #define.
Feeling: confidence 3/5, close, this is like a 1-off overflow on Codeforces.

## Block 2, after run 3 (~min 40)
Result: still 92/95, same 4.1 error. So more bits in y didn't change it: the problem is the coefficients themselves are rounded at 2^24. The notch is so narrow that a tiny coefficient error moves it. "You choose how many bits you keep of them" (source: problem.md section 4).
Next: coefficients at 2^30, take some bits back from y (2^14) so int64 does not overflow.
Feeling: confidence 3/5, annoying, but the error message is telling me what to try.

## Block 2, after run 4 (~min 56)
Result: host tests 95/95 ALL GREEN! The 30-bit coefficients fixed the big-value notch tests. Simulation now runs (no hang), but all the audio checks are red because engine_work still just sleeps, so tx is all zeros.
Feeling: confidence 4/5, filters are done. Good progress, but tired and engine/IRQ sounds like the "hardware" part I was avoiding.
Next block: wire the interrupt and thread in engine.c, copy half through both filters, q15_sat into tx, codec_done. I have 13 runs left and 6 hints.
BLOCK DONE

## Block 3, before run 5 (~min 62)
Doing: wired engine.c. ISR reads codec_status, records which half in a pending mask and gives a semaphore. engine_work sleeps on k_sem_take, then for each pending half runs fir_block then notch_block on rx+half*128, saturates into the same half of tx, and calls codec_done(half).
Expect: silence/stream checks start seeing audio; maybe block-deadline fails if processing is too slow.
Feeling: confidence 3/5, this is the first "hardware" code, fingers crossed on the IRQ/semaphore stuff.

## Block 3, after run 5 (~min 72)
Result: EVERYTHING GREEN, 21/21, 11/11 checks, verdict=pass! Slowest half final after 6.23 ms (under 8). Filter error -98.1 dBFS, hum -55.8 dBFS, whine -101.8 dBFS, silence -180 dBFS, loud passage -100.1 dBFS.
Feeling: confidence 5/5, honestly surprised it worked first try, the twin is a cool sim. My team gets the points.
Next: write the feedback the harness asks for.
BLOCK DONE