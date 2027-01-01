# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first: main.c, slidestage.c stub, ss_bench.c, ss.h, then skimmed problem.md (source: problem/problem.md). This is a Zephyr/Renode lab, not STM32CubeIDE, so the tooling is different from what I use at work. The pure functions in ss_pure.c are simple integer math; the target side needs TIM2 at 1 us, a timer interrupt toggling STEP, DIR/ENABLE pins via the given helpers, trapezoid profile from ss_move_shape/ss_interval_us, and a 20 ms pause on reversal.
Plan: write the five pure functions first and run the host sample tests.
Feeling: confidence 4/5, annoyance 1/5 (new toolchain).

## Block 1, check (~min 15)
Doing: wrote all five pure functions in ss_pure.c (source: problem.md "The pure functions") and ran check.
Result: 24/24 host cases pass first try. Good.
Feeling: confidence 5/5, annoyance 2/5 (typed 69 lines already, hit the block pace; Zephyr is still foreign).
Next: Block 2, the TIM2 interrupt and step loop in slidestage.c.
BLOCK DONE

## Block 2, run 1 (~min 25)
Doing: wrote slidestage.c with TIM2 at 83 prescaler (1 us), update interrupt toggling STEP via ss_pin_step, DIR/ENABLE via bench helpers, trapezoid from ss_move_shape/ss_interval_us, soft-limit refusal, zero-step done, reversal pause, answer from main after semaphore (source: problem.md "The timer", "The rules", renode/README.md).
Expect: build, host-tests, all run checks green if the timer and GPIO writes behave as in the spec.
Feeling: confidence 3/5; not my STM32 HAL, direct TIM2 registers in Zephyr feel naked. Run it.
Result: 17/25. R1, R5, R6, R7, R8, R16 pass; R2/R3/R4 fail, all pulses fired instantly after ENABLE with LOST speed. stage.log shows EN at 200018 and LOST at 200019: my timer_start() wrote EGR=UG which latched a pending update interrupt in the NVIC even though I cleared SR afterwards, so the ISR ran immediately. Fix: drop the EGR write in timer_start (PSC is already loaded by the UG in ss_start, ARR immediate with ARPE=0).
Expect: intervals respected, lost steps stop, position and reported go green.
Result: 25/25, every check green. Removed the EGR write in timer_start and the pulses are spaced correctly; position, reported and no-loss all pass. Run took 2 minutes wall (the twin itself was queued 15 min, not my fault).
Feeling: confidence 5/5, satisfaction high. Done in 2 runs and 0 hints. Zephyr was not that scary once TIM2 was just registers like on STM32, but the build/run loop is slow compared to my CubeIDE + debugger workflow.
BLOCK DONE