# Journal of Ana Georgescu

## Block 1, run 1 (~min 6)
Read problem.md, renode/README.md and the starter sources completely. Starter is a straight level-1 engine with one 50 Hz notch, limit-only gain and no clock-loss handling.

Changed:
- notch_state.h/notch.c: three independent stages (x1,x2,y1,y2 each), Q30 int32 coefficients, 12 guard bits, chained 50/150/250 Hz.
- gain_state.h/gain.c: remembers current gain, reset to 4096, linear ramp g+(G-g)(i+1)/128 in int64 with round-to-nearest then one saturation.
- engine.c: ISR stores the status and the half's codec_gain(); on CODEC_LOST it zeroes all of tx, resets the filters and drops any pending half. engine_work takes irq_lock around the whole half processing so a clock cut during work cannot race with tx writes, then codec_done(half) and unlock.

Notes on realism: the starter's "ready" single word and no lock around filter/tx is racy as soon as the lost-clock interrupt can arrive mid-half. Keeping interrupts off for the ~few ms processing in this model is ugly on real firmware (blocks UART/systick) but the half is 8 ms and the codec IRQ is level until status read; the real fix would be priority/timing checks or an ISR-side DMA, noted for mentors.

Expect: native tests pass, first run maybe block-deadline or accuracy issues to inspect.
Feeling: confidence 4/5, no frustration. Let's run.

## Block 1, run 1 result (~min 10)
Result: all 13 checks green on the first run, 26/26 points, 117/117 host cases. Slowest final 3.79 ms of 8 ms, so the thread-side processing with interrupts locked does fit the 16 MIPS budget. Filter error -93.5 dBFS, gain ramp -90.8 dBFS, power cuts -97.1 dBFS from 250 ms, hum -60.1 dBFS at worst. Host trust pass.

Mentor notes (realism / what students will struggle with):
1. The starter engine has a real race: CODEC_LOST can preempt engine_work mid-half, and the old half's write to tx can land after the ISR has cleared tx. Holding irq_lock across the whole filter+notch+gain is a valid lab shortcut but blocks every interrupt for ~4 ms; on real nRF/Zephyr this would hurt BLE/radio and logging, and one would normally compute into a shadow buffer, mark it with a generation counter, and copy/clear under a short lock or process in the codec IRQ with a carefully bounded budget.
2. The notches need 64-bit accumulators and extra fractional bits in the feedback state; students who keep y in integer steps or use 32-bit sums will see hum leak or instability at 50 Hz. Also each of the three stages must keep its own x1/x2/y1/y2; sharing one state between stages is an easy mistake.
3. The gain product needs 64 bits (sample up to ±32768 times gain up to 8192, and the 128-step ramp denominator), and saturation must happen once after the gain; a 32-bit product or saturating before the ramp clips the loud square incorrectly.
4. Power cut detail that will trip people: tx holds 240 samples of stale audio that will be played after the clock returns, not just the half they were working on. Clearing only the current half is not enough; clearing all of tx in the LOST ISR before the 30-60 ms return works.
5. The codec's "gain of the half that was filled last" must be sampled at/or right after the fill interrupt and stored with the half event; reading it later in the thread risks picking up the next half's gain if the thread is delayed.
6. Renode note: the twin behaves plausibly for the double buffer and codec timing, but the 8 ms deadline and 16 MIPS model do not capture flash/cache or interrupt latency of a real part; mentor should tell students the lock-everything approach is lab-only.

Feeling: satisfied, confidence 5/5. Lab is solvable in one pass for an expert; the challenge is in the race and fixed-point widths, which match real embedded pitfalls.
Next: none, task passed.

BLOCK DONE

