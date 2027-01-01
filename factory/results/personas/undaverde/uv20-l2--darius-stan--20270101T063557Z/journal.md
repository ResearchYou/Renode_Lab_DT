# Journal of Darius Stan

## Block 1 (~min 0)
Skimmed the problem. The examples at section 3 are the only concrete input/output I see: SYNC 0f 01 04 00 01 e2 40 be a5 and RESET 0f 05 01 00 88 ef. Both say CRC 16 CCITT-FALSE poly 0x1021 start 0xFFFF over all bytes before CRC, and 123456789 gives 0x29B1. That is the classic one I half remember from Python bit fiddling.

`frame.c` currently returns 0 / -1. Plan: write the bit-by-bit CRC loop and a frame_parse that checks the len byte and CRC and fills the struct by copying bytes. Expect host tests pass then run the twin to see what is red.

Feeling: confidence 3/5, frustration 2/5. Saturday night, too much text.

## Block 1, run 1 (~min 38)
Doing: wrote the CRC loop and frame_parse in frame.c.
Result: check says 9 cases, 0 failed. Run 1: 22/34 points, 13/17 checks. Frame check (bus-filter) is green! Build, pure functions, startup, conflicts, phase order, min-green, cycle-split, pedestrian, no-dark all green. Failing: corridor-offset (all 4 controllers off by up to ~2 s), green-wave (follows), holdover-silence (same offsets during silence), fail-safe-flash (fault not handled at all).
Feeling: confidence 3/5, frustration 3/5. Weird, control.c is untouched level 1, so why is corridor-offset already failing? Maybe because level 1 never reads SYNC so grid is arbitrary. Fail-safe I have not touched.
Next: read control.c and the SYNC/RESET examples to figure out how to align MAIN green to corridor_phase. Probably parse frames from uv_bus_get and adjust/restart the cycle at grid 0. Also watch fault line and RESET.
BLOCK DONE

## Block 2, run 2 (~min 69)
Doing: read uv_bus_get and the frame layout. Added bus receive + frame_parse in control.c, only handle RESET for broadcast/our address while in fail-safe; watched uv_fault_get for level 1 and entered PH_FAIL_FLASH flashing 50 ms on/off. Kept flashing until valid RESET, then startup again.
Expect: fail-safe-flash turns green, others unchanged.
Result: 25/34, 14/17. fail-safe-flash now PASSES (flashed 0.6 ms after fault). corridor-offset, green-wave, holdover-silence still fail; messages say MAIN green is ~0.4-2.4 s off its offset depending on controller.
Feeling: confidence 3/5, frustration 2/5. One check green per block, fine. The offsets differ per controller and stay constant, so it looks like I just need to read SYNC corridor time and start MAIN green when corridor_phase == 0.
Next: add SYNC parsing, keep a corridor clock that follows the 1 s SYNC, snap before first MAIN green, use slew_ppm after that, and wait for grid 0 at startup all-red.
BLOCK DONE

## Block 3, run 3 (~min 103)
Doing: added SYNC parsing and a corridor clock `corr` in ns that advances 1 ms plus ppm per tick. Before the first MAIN green I snap the clock from SYNC (and shift phase_start so startup timing does not jump); after that I set ppm = slew_ppm(corr - target). All phase timing (elapsed, phase_start, startup flash) now uses corr. On startup all-red I wait until corridor_phase(corr, offset[node], cycle) == 0 before MAIN green. On RESET I reset first_main so it waits for the grid again.
Expect: corridor-offset, green-wave and holdover-silence go green.
Result: check 9/9, run 3: 34/34 points, 17/17 checks! MAIN green off offset 2.20 ms, cycle change 1.20 ms, green wave band 0.998 of MAIN green, silence 2.20 ms, fail-safe flash 0.4 ms. PASS.
Feeling: confidence 5/5, frustration 1/5. Nice, submitting worked. Cool sim.
Next: write feedback.
BLOCK DONE