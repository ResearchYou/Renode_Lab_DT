# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter files first: main.c, ss_bench.c, ss_pure.c, slidestage.c. Then skimmed problem.md for the numbers (source: problem.md "The pure functions", "The stage and its rotor", "The rules").
Plan: Zephyr is new to me but the bench is just registers, so I'll hit TIM2 directly like on STM32 (1 us tick, IRQ 28) and keep a step ISR. Pure functions first, no libm (my own integer sqrt so Zephyr minimal libc doesn't bite me), then the whole target side in one go. The problem gives exact formulas, so the pure math is mechanical. Overengineering a state machine can wait; keep it simple.

## Block 1, check + run 1 (~min 12)
Doing: wrote all five pure functions with an integer sqrt (no libm), and the whole target side in one go: TIM2 at 1 us via direct registers, IRQ 28, STEP toggled in the timer ISR, ENABLE kept high from boot, reversal pause from the last pulse timestamp. (source: problem.md "The timer", "Where to start"; my own STM32 register knowledge)
Expect: host tests green, and maybe some run check red because I haven't seen Zephyr's IRQ plumbing before.
Result: check 24/24 host cases pass. run-twin 23/23, all checks pass, first try. No lost steps, pause and deadlines fine.
Feeling: confidence 5/5, satisfaction 4/5. Zephyr is mostly hidden here; the bench is just registers like our STM32 projects. The host suite was nice and exact. I would still prefer standard STM32 HAL/CubeIDE, but nothing annoyed me.
Next: nothing at level 1; maybe polish later if needed (e.g. turn ENABLE off between moves and handle y if it were used, but no need).
BLOCK DONE

