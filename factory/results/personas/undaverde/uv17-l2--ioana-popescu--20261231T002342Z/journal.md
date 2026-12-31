# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once from top to bottom. A lot of it is new to me: CRC, RS-485 frames, corridor
phase. I know pointers, structs, bit shifts from PCLP, so I'll go section by section like always.
Section 3 describes the frame and CRC clearly enough to copy into code. The starter frame.c has
stubs that return 0 and -1.
I will start with frame.c (CRC and frame_parse) because the host tests check it and I can test
quickly with `check` without spending a run. I'll use the formula from the problem: poly 0x1021,
start 0xFFFF, MSB first, no reflection, no final XOR.

## Block 1, after check (~min 28)
Did: wrote crc16_ccitt_false and frame_parse in frame.c (source: problem.md section 3 "Frames").
Typing 35 lines put me over the 25-line pace, so this block costs 28 minutes. I need to type
less per block.
Result: `check` says "tests: 9 cases, 0 failed". The CRC example 123456789 -> 0x29B1 passed.
Feeling: confidence 4/5, relieved the CRC worked first try (I was not sure about shifting the
uint16_t). A bit worried about the time budget now.
Next: read include/corridor.h and control.c carefully and plan the level 2 control loop (SYNC,
grid align, holdover, fault flash + RESET). I will probably need a run to see the bus logs.

BLOCK DONE

## Block 2, before run (~min 60)
Did: added level 2 logic to control.c (copied the starter loop and inserted changes):
- collect bus bytes in fbuf, call frame_parse, ignore bad CRC and frames not addressed to
  broadcast 0x0F or 0x10+node (source: problem.md section 3 and R8);
- on SYNC decode 4-byte big-endian corridor time; first SYNC sets my corridor clock,
  later ones compute error and slew_ppm to adjust the clock rate (source: plan.c helper
  comments and R9);
- on RESET start startup again, clearing fault;
- UV fault edge level 1 enters PH_FAIL_FLASH, latched until RESET, and flash now also runs
  for PH_FAIL_FLASH;
- startup and end-of-cycle go to PH_WAIT_ALIGN (all red) until corridor_phase <= 4, then
  MAIN green.
Typing 40 lines -> block costs 32 minutes; over pace again but under 50.
Expect: build passes, level 1 checks still pass, bus-filter and corridor-offset may pass or
show small timing error. Fault flash maybe works. Host tests unchanged.
Feeling: confidence 2/5. Writing `fbuf[2]` before checking length was tricky; I hope the
buffer logic doesn't eat a byte. Also unsure if `pred - ct` has the right sign for slew_ppm.
Next: run twin and read report.

## Block 2, after run (~min 64)
Result: 26 of 34 points. Passed build, host tests, run-completes, startup, conflict-free,
phase-order, min-green, pedestrian, no-dark, bus-filter, corridor-offset (4.2 ms, limit 5),
holdover-silence, fail-safe-flash.
Failed: cycle-split (controller 1 cycle lasted 18934.4 ms, expected 9469 +/- 20), slew-limit
(cycle length changed by 9462.8 ms), green-wave (controller 1/2 no MAIN green for platoon;
band starts 3.6 ms after platoon).
I think I see the bug: phase durations use my local `now`, but the corridor clock is
corrected by up to 600 ppm. Over a 9469 ms cycle that shifts corridor phase by up to ~5.7 ms,
so at the end of AR_CROSS the phase has already passed 0 by up to 5.7 ms; my WAIT_ALIGN
condition `cph <= 4` can miss it and then waits almost a whole extra cycle (18934 ms = 2
cycles). Also entering at cph up to 4 explains the 4.2 ms grid offset and the wave plank
starting late.
Next: measure phase durations in corridor time (`cnow`), and only start green at cph <= 1.

## Block 3, before run (~min 64)
Did: added `cnow = corr_ns / 1000000` and use it for phase_start and elapsed, so the plan's
durations are measured on the corridor clock. Changed WAIT_ALIGN threshold from 4 to 1.
Expect: cycle length back to ~9469 ms, slew change small, grid offset under 1-2 ms, green
wave passes.
Feeling: confidence 3/5. I think the missed cycle was exactly this phase overshoot, but not
100% sure.
Next: run twin.

## Block 3, after run (~min 69)
Result: 34 of 34 points, all 17 checks PASS! cycle off 1.30 ms, MAIN green off 0.68 ms,
grid offset 2.20 ms, slew change 2.00 ms, green wave band 0.999, holdover 2.20 ms, fault
flash 0.4 ms. Everything works.
Feeling: confidence 5/5, very relieved. The missed cycle really was the corridor-phase
overshoot from measuring durations on the local clock. I understand now why the problem
mentions 600 ppm and 6 ms.
Next: session passed, write feedback.

BLOCK DONE