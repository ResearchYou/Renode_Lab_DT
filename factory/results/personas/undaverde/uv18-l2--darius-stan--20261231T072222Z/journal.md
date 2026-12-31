# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md looking for examples. Saw CRC-16/CCITT-FALSE check "123456789" -> 0x29B1, and a frame is addr, type, len, payload, crc high byte first. frame.c is empty stubs so host-tests probably fail. I know bit loops from Python, let me just write the CRC loop and frame_parse.

## Block 1, check (~min 5)
Did: wrote crc16 and frame_parse in frame.c.
Result: check says 9 cases, 0 failed. Good.

## Block 1, run 1 (~min 10)
Did: submitted as-is.
Result: 22/34. Most level 1 checks green. Red: corridor grid (MAIN green off by up to 2700 ms), green wave, holdover silence, fail-safe flash. So I need to actually use SYNC frames and fault/reset, the control.c is still level 1.
Feeling: confidence 3/5, frustration 2/5. "too much reading" but bus-filter already passes, weird, maybe starter already knew frames? No, it says bad frames have no effect because everything ignored. Makes sense.
Next: make control.c listen to SYNC and align MAIN green to corridor grid, and flash on fault.
## Block 2, start (~min 38)
Doing: control.c is still level 1. I'll read SYNC frames and steer MAIN green to corridor_phase==0, keep clock rate with slew_ppm, and flash yellow on fault until RESET. No hint yet.
Expect: corridor-offset, green-wave, silence and fail-safe checks mostly green.
Feeling: confidence 2/5, this is a lot of code in one block.

## Block 2, run 2 (~min 60)
Result: 21/34. Corridor grid and fail-safe flash now green. But cycle is 12079 ms instead of 6040 — I missed the grid and waited a full extra cycle. Ped and green wave broke because of that. I think my phase durations are counted in local ms while I steer the corridor clock with rate up to 600 ppm; over a 6 s cycle that's up to 3.6 ms, so I arrive at all-red just after the grid and wait a full cycle.
Next: count phase elapsed in the corrected corridor clock, not local `now`.
Feeling: frustration 3/5, the judge moved the goal (cycle check broke). Confidence 3/5 I know the bug.
## Block 3, run 3 (~min 80)
Doing: switched phase timing to the corrected clock (`cms`), kept an offset `coff` to map it to corridor absolute time for the grid.
Expect: cycle back to ~6040 ms, ped and green wave green, silence holds.
Feeling: confidence 3/5, hope I didn't break startup flash.
Result: 34/34, all 17 checks green. Green wave band 0.998. Nice, the clock fix was the whole thing.
Feeling: confidence 5/5, relieved. "cool sim tho". Too much reading in the problem, but the examples and judge verdicts were enough.
BLOCK DONE