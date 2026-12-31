# Journal of Andrei Ionescu

## Block 1, start (min 0)
Skimmed the starter first: mp_pure.c and medpanel.c are empty stubs, mp_io.c gives me the pump registers, display write and input read. Fine. Zephyr is new to me (I'm an STM32 HAL/CubeIDE guy) but the wrappers hide most of it. Problem is a rotary encoder + debounce + alarm display; the five pure functions are trivial. I'll write them all now, then the panel loop, then run the twin once instead of wasting runs.
Plan: mp_pure.c (debounce 30ms, quadrature table, thresholds, priority), then medpanel.c polling at ~2ms with IRQ edge callback for the encoder, 30ms debounce on push, row formatting. Reading the problem again only if something is red.

## Block 1, check 1 (~min 33)
Wrote both files in one go (116 lines, over the 70 pace so the block is charged ~33 min — annoying, but I'd rather not dribble). `check`: 21/21 host cases pass first try. Encoder ISR accumulates raw quarter steps; I wait 30 ms after the last edge before applying the pending delta so contact bounce nets out and I don't clamp wrongly at 10/250. Push goes through mp_debounce_step and only toggles on the 0->1 transition. Row 1 picks from the priority function. Expect: build green, host green, alarm/priority/status/encoder/step green. Running the twin now.

## Block 1, run 1 (~min 33)
Result: 17/17, 9/9 checks green on the first twin run. Host suite 227/227. Sim reached 20.71 s in ~14 s CPU.
Feeling: confidence 5/5, satisfaction 4/5. Honestly the Zephyr side is just wrappers; the only trap was the typing budget, and 116 lines cost me 33 minutes for a lab I finished in one shot. Reading the 500 ms/400 ms limits and putting the pending-delta settle before applying the clamp saved the bounce/clamp edge case. Would be nice if the harness didn't charge slower typing like a wall-clock monitor — in industry nobody's paid by lines per 20 minutes.
Next: done.

BLOCK DONE

