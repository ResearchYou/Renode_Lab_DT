# Journal of Andrei Ionescu

## Block 1 (start)
Read the starter code first (main.c, control.c, seq.c, plan.c, corridor.h), then skimmed problem.md because the starter references rules I had not seen. The Zephyr bits in main.c are given, fine; I only write three files. The task is a signal controller: pure helpers in seq.c/plan.c plus a control loop in control.c. Wrote the pure functions straight away: clearance = ceil(width/12) bench ms, offset = travel-2 mod cycle (0 for 0), corridor_phase subtraction mod cycle, slew clamp +/-600, seq_step normal six phases, seq_aspects masks. Judgment call: startup/fail flash returns only both yellows when lit (problem says pedestrian lamps dark) even though R7 header wording is ambiguous about the pedestrian group during flash. Result: `check` compiled cleanly and the 8 host cases passed. Scope of the hidden host suite is bigger than these 8, especially seq_aspects for flash/fail/preempt phases.
Feeling: confidence 4/5, frustration 2/5. Pure arithmetic is easy; the hidden lamp-mask expectations for PH_FAIL_FLASH/PED are a guess.
Next: write uv_control: startup flash 1500 ms, all red 500 ms, then the plan cycle, then pedestrian button with debounce.

## Block 2, run 1 (~min 32)
Doing: wrote control.c. Start-up flash 1500 ms (50 ms lit/dark), all red 500 ms, then the six-phase cycle on absolute deadlines so the cycle does not drift; button edges debounced 30 ms on rising edges; a press is consumed at AR_MAIN -> G_CROSS and starts the 300 ms walk + flashing clearance at the start of CROSS green. Sleeps are capped at 50 ms to drain the button ring (sleep, not spin).
Expect: build passes, startup/conflict/phase/cycle/pedestrian checks mostly green. The startup pedal group (all ped lamps dark during flash) is my main uncertainty versus R7.
Feeling: confidence 3/5, frustration 2/5. The 50 ms wake cap feels ugly; industry code would use an ISR event and a tickless wait.
Next: build and run the twin.

## Block 2, run 1 result (~min 39)
Result: 15/18, 67/67 pure, startup/conflicts/phase-order/min-green/cycle/no-dark all green. Pedestrian failed on controllers 0 and 3: two presses 1 s apart during MAIN green; my loop queued the second and served it a full cycle later (> one cycle). Fix: when a walking/clearance phase ends during CROSS green, if another request is pending and 300+clearance still fits before MAIN, start it immediately in the same CROSS green. Feels obvious in hindsight; a FIFO one-per-cycle is not enough.
Feeling: confidence 4/5, frustration 2/5.

## Block 2, run 2 result (~min 56)
Result: still 15/18 but different failure: 4 walks for 5 presses on controllers 0..2, and results worst clear_dev 1333 ms. Saw it: when one ped phase ended I started the next walk on the very next tick, so PED_G never went red between them and the grader (rightly) saw one giant merged phase. Added a 100 ms PED-red gap (ped_cool) before another walk can start in the same CROSS green, and require now >= ped_cool before consuming.
Feeling: confidence 4/5, frustration 3/5. Clear_dev 1333 was the clue; should have caught it from the lamp sequence.
## Block 2, run 3 result (~min 63)
Result: 18/18 passed. All checks green: startup 0.4 ms, no conflicts, yellow/all-red within 0.4 ms, min green 2687 ms, cycle off 2.0 ms, walk 0.4 ms, clearance 0.4 ms, ped delay 0.405 cycles. 67/67 pure, trusted files unchanged, simulation completed on the given tick.
Feeling: confidence 5/5, satisfaction high. The 50 ms wake cap is wasteful compared to what I would do with an STM32 EXTI event + tickless sleep, but it kept the button ring drained and the emulator stayed well under its CPU budget.
Next: done; write feedback if the harness asks.

BLOCK DONE

