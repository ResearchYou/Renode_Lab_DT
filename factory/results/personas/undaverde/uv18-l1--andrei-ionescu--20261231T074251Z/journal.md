# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first: main.c sets up lamps/button IRQs and calls uv_control; seq.c/plan.c/control.c are stubs. Then skimmed problem.md. It is a 4-board STM32F4 Zephyr/Renode lab, but level 1 is just a local traffic light FSM plus some pure math functions. Zephyr here is mostly sleeping and writing GPIO masks through the helpers.
Pure functions first, like the statement says. clearance is width/12 ceil at 10x bench clock; offset is (travel-2) mod cycle; corridor phase = (corridor - offset) mod cycle; slew clamps -200*err to +/-600. seq_step is a 6-state cycle; seq_aspects maps phase/ped_mode/flash_on to the lamp byte. I'll write seq.c and plan.c now and run check. Control loop next block once the math is green.

## Block 1, check (~min 23)
Did: wrote plan.c and seq.c (82 typed lines, already over the 70-line pace so this block costs 23.4 min).
Result: `check` passed all 8 sample cases on first try.
Feeling: confidence 4/5. The pure functions were straightforward, the modulo sign was the only thing I double-checked. Annoyed that the typing meter charges 23 minutes for 82 lines; the tooling is a bit precious about typing speed.
Next: write control.c with the start-up flash, all-red gap, the six-phase cycle from absolute scheduled boundaries, and the debounced pedestrian request. Then run the twin.

## Block 2, before run 1 (~min 56)
Did: wrote control.c: 1500 ms yellow flash (50/50) from boot, 500 ms all-red, then the six phases on absolute boundaries from the first MAIN green so the cycle cannot drift. Button debounced at 30 ms using the edge timestamp; pending requests are consumed only on AR_MAIN->G_CROSS. Ped green 300 ms then flashing clearance, sleeping on every flash toggle boundary (no polling).
Expect: compiles against Zephyr, start-up and cycle checks green, pedestrian maybe some timing edge I missed.
Frustration: 116 lines typed means this block is charged 33 minutes. The best code I write is the slowest to type.

## Block 2, after run 1 (~min 60)
Result: 15/18, everything passed except pedestrian. Two presses on controller 0 only 0.84 s apart (20.460 and 21.307); my one-walk-per-CROSS-green queue made the second wait a full extra cycle and miss the 1-cycle deadline. The grader wants one walk for each press, and there is plenty of CROSS green left, so I now serve queued requests sequentially within the same CROSS green, with a 50 ms PED-red gap between them, as long as walk+clearance finishes before MAIN green.
Expect: both presses served within the same CROSS green, pedestrian check green.
Note: 132 lines typed already, 37.7 min charged for this block; close to the 140 limit.

## Block 2, before run 3 (~min 98)
Result of run 2: still pedestrian fail, now controller 2 press at 18.070. The presses were at 17.048 and 18.067 during CROSS green, but I slept until the end of CROSS green and only saw them next cycle. The second walk then began 6.295 s after the press, 55 ms over the 6.240 s cycle limit. Root cause: no wakeup on button during an idle CROSS green. I capped the sleep to 20 ms while in PH_G_CROSS with no active walk, so a press is picked up promptly and starts its walk in the same CROSS green. That is still sleeping, not busy-polling.
Expect: all presses served promptly, pedestrian check green.

## Block 2, after run 3 (~min 62)
Result: 18/18, all 11 checks pass. Pedestrian: walk after at most 0.322 cycles (limit 1), walk off 0.19 ms, clearance off 0.30 ms. Cycle off 2.00 ms (limit 20), MAIN green off 0.80 ms (limit 30).
Feeling: confidence 5/5. The math and state machine were easy; the only real traps were button bounce and queued presses needing to be served inside the same CROSS green. Zephyr itself barely got in the way here because main.c does the GPIO/UART setup; still not enough to put "Zephyr" on a CV with a straight face, it was mostly k_sleep and structs. The typing meter charging 38 minutes for 135 lines is annoying, and the 20 ms sleep slice in CROSS green feels like a hack compared to a real ISR-driven event queue (in STM32 HAL I'd wake a task from the EXTI callback with a semaphore; here the ISR only fills a ring I have to poll). But it passes and is safe.
Next: done, session passed.