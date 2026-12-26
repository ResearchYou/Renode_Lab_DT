# Journal of Ioana Popescu

## Block 1 (~min 0-20)
Read problem.md once, then sections 3-5 again. I started with q15_sat and the FIR because that is the first thing in the problem's "where to start".
Changed: q15_sat clamps to 32767/-32768. fir_state keeps a 64-entry ring of past samples and a position. fir_block accumulates the 63 products in int64_t, rounds by adding 16384 and shifting 15, and keeps the history across blocks (source: problem.md section 3 "The input goes on from block to block").
Expect: build should be fine; the notch is still a stub, so native-tests will fail on the notch part for now.
Feeling: confidence 3/5, a bit nervous about the 64-bit ints on a 16 MIPS CPU but the sum can be ~2.1e9 so int32 is close to the limit.
Next: write the notch with Q30 coefficients and y kept with some fractional bits.
## Block 2 (~min 20-43)
Doing: wrote notch_block with Q30 coefficients (source: problem.md section 4 "You choose how many bits you keep") and y kept with 12 fractional bits so rounding does not ring forever; x history kept as integers. Wrote engine.c with a semaphore given from the codec interrupt, pending half mask, filters, q15_sat into tx, codec_done after the half is written.
Expect: build and maybe run-completes; native-tests should pass if my fixed point is close enough.
Feeling: confidence 3/5, not sure about the 64-bit multiplications time in the 8 ms window or my Q30 constants.
Next: run-twin and read the report.
## Block 2, after run 1 (~min 43)
Result: all 11 checks green, 95/95 host cases right. Largest filter error -98.1 dBFS, hum -57.0 dBFS, slowest half final after 4.79 ms. Mi-a venit o piatra de pe inima. So the Q30 coefficients and 12 fractional bits for y were enough, and the thread woke up in time.
Feeling: confidence 5/5, relieved and a bit surprised it worked first try.
Next: done; write feedback.
BLOCK DONE

