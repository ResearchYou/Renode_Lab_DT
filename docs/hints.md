# Hints for GaraVoce, level 1

From gentle to specific. Take one, try, then come back.

1. **Order of work.** `q15_sat` and `fir_block` need no simulation: `tests/run.sh` tells you in a second whether they work. Start
   the cabinet only when they do.
2. **Reading a failing line.** The first wrong output matters. Wrong only in out[0] to out[61] of a later block: the past. Wrong everywhere:
   the sum, the shift or the coefficients. Wrong only where the value is large: the limits.
3. **The width of the sum.** The largest magnitude is 63958 x 32768. Compare it with 2^31. And what is it when you shift each product left by one, as for
   a q31 result?
4. **Where to shift.** One product of two q15 numbers has 30 bits after the binary point, the output has 15. If you throw bits away 63 times, you
   make 63 errors in the same direction. Once is enough.
5. **What the filter remembers.** For its first output the block needs the 62 inputs before it. After the block, which 62 inputs will the next one need?
6. **One line of samples.** The formula is simplest when the past and the block lie one after the other in one array: then `x[n-k]` needs no case distinction.
7. **Which half.** `codec_status` says which half of `rx` has just been filled. The codec has left this half and will not touch it for 8 ms: read this
   half of `rx`, write the same half of `tx`. The other half is the one the codec works in.
8. **From the interrupt to the thread.** Read the status once per interrupt, for reading clears it. Keep it in a `volatile` variable and wake the thread with a
   semaphore: `K_SEM_DEFINE`, `k_sem_give` in the interrupt, `k_sem_take(..., K_FOREVER)` in `engine_work`.
9. **`block-deadline` says "it changed after codec_done".** `codec_done` is the last thing you do with a half. Who still writes to it?
10. **`block-deadline` says "not reported within 8 ms".** 8 ms are 128,000 instructions, 1,000 for each sample, 15 for each product. `float` without a
    floating-point unit takes more than 100 instructions for each product and sum.
11. **`loud-passage` is red, the rest is green.** The exact output is beyond 32767 there. Look at the type your value has when it reaches `q15_sat`, and
    at what happens after it.
12. **Quiet and equal everywhere (`whine-rejection`: too quiet).** You shift once too often. The coefficients add up to 1.0: a constant input must come out as itself.
