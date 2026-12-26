# Hints for GaraVoce, level 2

Converted from `docs/hints.md` (the same texts, one heading per hint, numbered again).

## Hint 1: Order of work

`q15_sat`, `fir_block` and `notch_block` need no simulation: `tests/run.sh` tells you in a second whether they work. Start
   the cabinet only when they do.

## Hint 2: Reading a failing line

The first wrong output matters. Wrong only in out[0] to out[61] of a later block: the past. Wrong everywhere:
   the sum, the shift or the coefficients. Wrong only where the value is large: the limits.

## Hint 3: The width of the sum

The largest magnitude is 63958 x 32768. Compare it with 2^31. And what is it when you shift each product left by one, as for
   a q31 result?

## Hint 4: Where to shift

One product of two q15 numbers has 30 bits after the binary point, the output has 15. If you throw bits away 63 times, you
   make 63 errors in the same direction. Once is enough.

## Hint 5: What the filter remembers

For its first output the block needs the 62 inputs before it. After the block, which 62 inputs will the next one need?

## Hint 6: One line of samples

The formula is simplest when the past and the block lie one after the other in one array: then `x[n-k]` needs no case distinction.

## Hint 7: Which half

`codec_status` says which half of `rx` has just been filled. The codec has left this half and will not touch it for 8 ms: read this
   half of `rx`, write the same half of `tx`. The other half is the one the codec works in.

## Hint 8: From the interrupt to the thread

Read the status once per interrupt, for reading clears it. Keep it in a `volatile` variable and wake the thread with a
   semaphore: `K_SEM_DEFINE`, `k_sem_give` in the interrupt, `k_sem_take(..., K_FOREVER)` in `engine_work`.

## Hint 9: `block-deadline` says "it changed after codec_done"

`codec_done` is the last thing you do with a half. Who still writes to it?

## Hint 10: `block-deadline` says "not reported within 8 ms"

8 ms are 128,000 instructions, 1,000 for each sample, 15 for each product. `float` without a
    floating-point unit takes more than 100 instructions for each product and sum.

## Hint 11: `loud-passage` is red, the rest is green

The exact output is beyond 32767 there. Look at the type your value has when it reaches `q15_sat`, and
    at what happens after it. And limit once, at the very end: the notch needs the true value.

## Hint 12: Quiet and equal everywhere (`whine-rejection`: too quiet)

You shift once too often. The coefficients add up to 1.0: a constant input must come out as itself.

## Hint 13: `hum-rejection`: which bits of a coefficient matter

The notch is where b1 says: b1 / b0 = -2 cos(2 pi f / 16000). At 50 Hz the cosine is 0.99981. How far does f move
    when b1 changes by 1/16384? You have room for 30 bits behind the binary point.

## Hint 14: `idle-noise`: which bits of y matter

The rounding of y can hold the feedback still while it is up to 0.5 / (2 pi 50 / 16000)^2 = 1297 units of the last bit away from 0. If the
    last bit is one step, that is loud. Keep y with more bits than you give away: 10 are enough, 12 fit.

## Hint 15: Overflow in the notch

A coefficient with 30 bits times a y with 12 more bits does not fit 32 bits. `int64_t` for the sum costs a few instructions for each product, and there is time.

## Hint 16: What the notch remembers

Two inputs and two outputs, the outputs with all the bits you keep, not the ones you gave away.

## Hint 17: Three notches

One function for a section, called three times with other coefficients and *another past*. The output of one is the input of the next.

## Hint 18: The ramp

Multiply first, divide last: `now * 128 + (target - now) * (i + 1)` is exact. With a sample that product no longer fits 32 bits.

## Hint 19: `gain-ramp` is red though the ramp looks right

Does it start where the last one ended? Is the gain that of this half, read after its interrupt and before the next one?

## Hint 20: `loud-passage` turned red with the gain

The filters give up to 64,000. Turned down to a half that fits again, unless you have limited it before.

## Hint 21: The power cut: what to do

Only one thing is required: `tx` holds 256 zeros when the codec comes back. It is away for at least 30 ms, and you hear of it when it leaves.

## Hint 22: The power cut: who writes last

The interrupt can come while `engine_work` is in the middle of a half. If the interrupt clears `tx`, the half is written over the
    zeros afterwards. Clear it where the writing is done.

## Hint 23: After the power cut every sound is wrong

The codec starts with half 0, whatever half it was in. Do you read which half is filled, or count?
