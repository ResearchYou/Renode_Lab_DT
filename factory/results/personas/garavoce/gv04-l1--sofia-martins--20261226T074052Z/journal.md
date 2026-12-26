# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem/problem.md and the starter files. Writing down the words I had to look up or that are not defined:
- sample: signed 16-bit, -32768..32767; 16,000/s.
- half/block: 128 samples, 8 ms. "filled" = codec wrote last sample of a half of rx and raised interrupt.
- final = codec_done called for a half of tx; does not change until played.
- q15: whole number divided by 32768; 16384 = 0.5.
- limit/saturate: clamp to [-32768, 32767].
- rms: sqrt(mean of squares). dBFS: 20 log10(rms/32768). -80 dBFS is rms 3.3 (problem gives example).
- notch: removes one frequency. feedback: uses earlier outputs.
- exact output: both filters with no rounding, then limited once. error = mine minus exact.
- DMA is spelled out ("direct memory access"). "codec" is not defined in the table; I know it is the audio chip from context. "ISR" appears in starter file name codec_isr, not defined (I think interrupt routine).
- "whine between 5 and 7 kHz" and "hum at 50 Hz"; grid 50 Hz, 25 kV supply.

Equations from section 3 (FIR):
  y[n] = sum_{k=0}^{62} h[k] * x[n-k], h in q15.
  The exact output has to be in sample steps, so the q15 sum must be divided by 32768.
  Width: sum |h| = 63958; worst |x| = 32768 (value -32768).
  63958 * 32768 = 2,095,775,744 < 2,147,483,647, so int32_t just fits. Adding 16384 for rounding would still fit (2,095,792,128).
  Rounding is left to us; error may differ from exact by 1 step. History: first 62 samples of a block need the last 62 inputs of the previous block; before first block all 0.
Noise filter (section 4): coefficients are decimal constants, I must choose fixed-point bits myself; output y is fed back so rounding comes back; y may be beyond 16 bits, only limit at the very end with q15_sat.

Plan this block: q15_sat, then fir_state.h and fir_block (only the width math first), check with `typing-left` to stay in pace.

## Block 1, stop (~min 20)
Did: q15_sat now clamps above 32767 and below -32768. fir_state.h keeps hist[62] (oldest at 0, newest at 61). fir_block computes the 63-term q15 sum in int32_t (just fits: max 2,095,775,744), rounds to nearest sample step by adding 16384 to the nonnegative magnitude and shifting by 15, and shifts hist to the last 62 samples of the block.
Result: not run yet. `typing-left` said 23 typed lines, so this block stays at 20 minutes.
Feeling: confidence 3/5, frustration 2/5. The FIR sum width worried me until I checked 63958*32768 fits int32_t; still not sure about the C pointer/struct syntax for the history index.
Next: write down the notch equation and decide the fixed-point bits before coding; then notch.c and engine.c.
BLOCK DONE

## Block 2, start (~min 20)
Writing the notch down before coding:
  y[n] = b0 x[n] + b1 x[n-1] + b0 x[n-2] - b1 y[n-1] - a2 y[n-2]
  b0=0.996088350, b1=-1.991792689, a2=0.992176700.
I need two past x and two past y.
Bit choice: poles at radius sqrt(a2)=0.99608, so anything rounded in y comes back about 1/(1-r^2) ~ 128 times in energy (rms gain ~11). I will keep 16 fractional bits in x and y (rounding ~1.5e-5 sample, feedback noise well under the 3.3 rms of -80 dBFS). Coefficients: 24 fractional bits, scale 2^24 = 16,777,216; resolution 6e-8 moves the 50 Hz notch by roughly 0.004 Hz, much less than the 0.2 Hz hum spread and 20 Hz width. Products need int64_t: (1.99*2^24)*(~10^5*2^16) ~ 2e17, far below 9e18. Constants rounded at compile time (no float in firmware).
Plan: notch_state.h and notch.c only this block, to stay at pace.

## Block 2, stop (~min 40)
Did: notch_state.h now has x1, x2, y1, y2 in Q16 (int64_t). notch.c scales coefficients by 2^24 with compile-time rounding, accumulates in int64_t, rounds back to Q16 for feedback, and only converts to int32_t sample steps at the end with symmetric rounding.
Result: not run yet. typing-left: 20 typed lines, block costs 20 minutes.
Feeling: confidence 3/5, frustration 2/5. I am fairly happy with the poles/rounding estimate, but I have not compiled the int64_t constant casts yet; also slightly unsure whether `static const` initialization with a double cast is allowed by the compiler the way the problem's `(int32_t)(0.5 * 1024)` example suggests.
Next: engine.c (semaphore, ISR records filled half, thread processes same half and calls codec_done), then first run-twin.
BLOCK DONE

## Block 3, before run 1 (~min 40)
Doing: engine.c now has a kernel semaphore work_sem (init count 0, limit 2) and a pending bit mask. codec_isr reads codec_status, ORs HALF0/HALF1 into pending, gives the semaphore. engine_work waits with k_sem_take(K_FOREVER), clears pending inside irq_lock, filters the filled half into a local int32 buf, limits into the same tx half, then codec_done(0/1). If both bits are set it handles both.
Expect: build and native-tests should pass (q15, FIR, notch); the cabinet checks will show whether stream order and deadline work.
Feeling: confidence 3/5, frustration 3/5. The C struct/pointer and interrupt lock syntax are the part I am least sure about.
Next: run-twin.

## Block 3, after run 1 (~min 44)
Result: build PASS, trusted-inputs PASS, host tests 93/95. Only the two notch-beyond-16-bits cases fail, by about 4.09 steps (got 43117, exact 43121.09). All other host tests (q15, FIR, notch constant/hum) pass. Cabinet checks not run yet.
Diagnosis: 4.09 > 4 is too big to be output rounding (0.5). The notch transfer function has huge cancellation near 50 Hz (numerator and denominator at DC are both ~3.84e-4), so my 2^-24 coefficient rounding (~6e-8) times a 60000 input gives a few steps of error. I need more coefficient bits.
New choice: coefficients Q30 (resolution ~9e-10, expected error <0.1 step), and keep feedback y in Q10 instead of Q16 so B1*y stays safely inside int64_t even for large y. Q10 rounding gives ~1e-3 step rms through the feedback, far below the 3.3 rms of -80 dBFS.
Feeling: confidence 4/5, frustration 2/5. Relieved the engine compiled; this is a clear numerical-precision fix.
Next: change scale/shifts in notch.c and comment in notch_state.h, run again.

## Block 3, after run 2 (~min 65)
Result: ALL CHECKS PASS — 21/21 points, 11/11 checks, 9/9 task checks. Host tests 95/95. Simulation reached 12.02 s, delay 256 samples, slowest half final after 5.38 ms (<8 ms), filter-accuracy largest error -97.7 dBFS, whine -121.9 dBFS, hum -56.6 dBFS, silence -90.3 dBFS, loud passage -100.5 dBFS.
Feeling: confidence 5/5, relief 4/5, a little proud. The hum margin (-56.6 vs -45 dBFS) is only about 11 dB; the Q30 coefficients were clearly necessary after the Q24 failure.
Note on ambiguity: the "notch-beyond-16-bits" host test name appeared only in the run output, not in problem.md; the 4-step tolerance in section 6 was the only warning about how precise the coefficients had to be. `tests/run.sh` was mentioned in the problem but not available as a terminal command here; run-twin was the only way to see host test results.
BLOCK DONE