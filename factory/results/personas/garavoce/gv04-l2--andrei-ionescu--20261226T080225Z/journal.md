# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter files first (firmware/src/fir.c, notch.c, gain.c, engine.c, headers). This is Zephyr, not STM32Cube/HAL, so the IRQ_CONNECT / K_SEM stuff is new to me, but it looks close enough to FreeRTOS. Then skimmed problem.md: three notches instead of one, linear gain ramp with one saturation after the gain, and the codec can lose its clock and must get zeros in tx.

Plan: put three notch state structs in struct notch and loop over 50/150/250 Hz coefficients with the same Q30 + guard 12 scheme as the starter (make y1/y2 int64 so nothing overflows on the full-scale square wave). Gain: keep current gain in struct gain (reset to 4096), compute the Q12 ramp as in* (g*128 + (G-g)*(i+1)) / 2^19 and saturate once with q15_sat. Engine: read codec_gain() in the ISR when a half is filled, pass it to gain_block, and on CODEC_LOST bump an epoch and zero all of tx in the thread; if a lost interrupt lands while a half is being processed, throw that half away and zero tx again so no stale samples survive after the zeroing. No floating point in the hot path except compile-time constants.

Expected: native samples should pass after `check`; run-twin will tell about the rest. Wrote all of it before running, as usual.

## Block 1, run 1 (~min 20)
Tried `check` first, but this lab has no quick check, so straight to `run-twin`.
Result: everything green on the first try. Build ok, host tests 117/117, simulation 16.02 s, 13/13 checks and 26/26 points. Filter error -93.3 dBFS, hum rejected to -50.1 dBFS (limit -45), loud passage -97.5 dBFS, gain ramps -91.4 dBFS, power cuts clean with -97.1 dBFS after 250 ms. Worst half final after 4.47 ms out of 8 ms.
Feeling: confidence 5/5, frustration 1/5. The Zephyr IRQ_CONNECT and k_sem_take API is not bad once you map it to FreeRTOS; the triple notch with Q30 and 12 guard bits was straightforward, and the int64 y1/y2 avoided any worry about overflow. Reading the starter first and writing the whole thing in one go paid off; no hints needed, which is how I like it.
Next: done. Session over, will fill in the feedback the harness asks for.

BLOCK DONE

