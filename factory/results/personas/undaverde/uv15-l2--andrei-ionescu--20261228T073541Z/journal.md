# Journal of Andrei Ionescu

## Block 1, start (min 0)
Doing: read the starter first (main.c, control.c, seq.c, plan.c, corridor.h), then skimmed problem.md. Zephyr devicetree/devicetree stuff is new, but the C is straightforward; this is basically an STM32 bare-metal state machine with a UART ring buffer.
Plan: implement CRC-16/CCITT-FALSE and frame_parse in frame.c first, plus plan_decode, then rewrite control.c to listen on the RS-485 ring, latch SYNC, align MAIN green to corridor_phase, and handle fault/RESET flashing.
Source: problem.md section 3 for frame layout and CRC; section 4 for R8..R14.
Feeling: confidence 3/5, annoyance 2/5 (why not CubeMX). Let's see the build output.

## Block 1, run 1 (~min 5)
Doing: wrote frame.c CRC/parse/plan_decode, wired RS-485 parser into control.c (resync on bad len/CRC, addr filter, SYNC/PLAN/RESET), grid wait with cph<=3ms and CROSS shortened/lengthened to hit next grid, fail-flash latch. check passed 9/9.
Expect: build and host-tests green; bus-filter/corridor-offset/green-wave maybe some issues on first run.
Result: 26/34. Build, host, startup, conflict, phase-order, min-green, pedestrian, no-dark, bus-filter, corridor-offset, holdover, fail-safe all pass. Only controller 3 fails cycle-split (one cycle 12232 ms = double 6116), slew-limit (change 6116) and green-wave (missed a MAIN green). So controller 3 skipped a grid boundary once: at AR_CROSS end its computed cph was just over my <=3 ms window, so it went to WAIT_ALIGN and waited a whole cycle.
Feeling: confidence 3/5, frustration 2/5 (toolchain not the problem, my own 3 ms threshold). Next block: record the real arrival timestamp of the SYNC frame (I used now instead of bt), widen the late-start window when already at the boundary, and stop wasting typing budget.

## Block 2, run 2 (min ~42)
Doing: SYNC base now uses the first byte's real arrival time rt[0] instead of loop now (the old value lagged by up to a couple of ms, so controller 3's predicted cph came out >3 at AR_CROSS end and it waited a whole cycle). Moved the "already at boundary" threshold to cph<=4 and WAIT/ALLRED to <=2. Source: past run log + my own reasoning.
Expect: controller 3 stops skipping cycles; cycle-split, slew-limit, green-wave go green. Host check 9/9 still.
Result: 34/34, all 17 checks pass. Cycle off by 1.6 ms, grid max error 2.2 ms, gradual correction 2.8 ms, green-wave band 0.999. Controller 3 no longer skips cycles.
Feeling: confidence 5/5, satisfaction 4/5 — the timing fix was exactly the timestamp lag. Zephyr substrate aside, the lab is mostly a plain state machine; the frame parser and grid logic were the real work.
Next: done. Write feedback if the harness asks.

BLOCK DONE

