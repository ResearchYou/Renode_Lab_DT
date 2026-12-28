# Journal of Ioana Popescu

## Block 1, minute 0-10
Read problem.md once top to bottom, then opened the four firmware files. The level 1 control
loop already works; frame.c is empty and control.c is only level 1. I know CRC only by name,
so I used the algorithm from section 3 (poly 0x1021, start 0xFFFF, no reflection/final XOR)
and the `123456789` -> 0x29B1 example to check myself.
Doing: wrote crc16_ccitt_false and frame_parse in frame.c (source: problem.md section 3).
Expect: host test for CRC passes.
Result: check says tests: 9 cases, 0 failed. Good, CRC matches the example.
Feeling: confidence 3/5, frustration 1/5. The CRC worked first try, but control.c for level 2 looks much bigger and I am a bit worried about the clock correction math.
Next: in the next block work on control.c: parse bus frames, sync to corridor time, fault/reset.
## Block 2, start (~min 25)
Doing: added RS-485 frame assembly, validation and SYNC handling with a software corridor
clock and slew_ppm correction to control.c. Still using the level 1 phase timing for now.
Expect: it builds; corridor-offset will likely still fail because phases are not aligned yet.
Next: run-twin to see the baseline.
Result: 24/34. Build, host, startup, conflict, phase order, cycle, pedestrian, bus-filter and
holdover pass. corridor-offset fails by 0.6-2 s (expected), green-wave fails because of that,
and fail-safe-flash has no reaction at all yet.
Feeling: confidence 3/5, frustration 2/5. The bus filtering worked and my clock code did not
break anything, but I still have to make the phases actually follow corr_ns and add the fault.
Next: rewrite phase timing to use corr_ns and wait for the grid before MAIN green, and handle
the lamp fault + RESET.

## Block 3, start (~min 57)
Doing: changed phase timing to run on the corridor clock corr_ns, added PH_WAIT_ALIGN before
every MAIN green (startup and cycle), keeping the planned phase durations via pstart_ns.
Expect: corridor-offset and green-wave pass; fail-safe still fails.
Next: run-twin.
Result: 4/34, almost no greens at all. The grid-wait target was recomputed every millisecond
and if corr_ns stepped past the exact offset without landing on it, it jumped a whole cycle.
Only controller 2 (where the ns stayed on exact ms) got green. I fixed it by storing the
target in pstart_ns once and just waiting for corr_ns >= pstart_ns.
Feeling: confidence 3/5, frustration 4/5, that was a silly bug but at least I see why.
Next: run-twin again.
Result: 31/34! Corridor offset is now 0.8 ms off (limit 5), green wave band 0.999, slew 2 ms,
holdover 0.49 ms. Only fail-safe-flash still fails because I have not added the fault line yet.
Feeling: confidence 4/5, relief. The grid math finally works; just the fault/reset part left.
Next: read uv_fault_get and RESET handling, flash both yellows and restart on RESET.

## Block 4, start (~min 78)
Doing: poll uv_fault_get; on a fault edge latch fault, enter PH_FAIL_FLASH, flash both
yellows 50 ms on/off and ped dark; accept valid RESET for us and restart the start-up
sequence (flash, all red, wait grid). Added the fail-safe flash timer.
Expect: fail-safe-flash may still have edge problems, but let's see.
Next: run-twin.
Result: 34/34, all 17 checks pass! Fail-safe flash reacts 0.4 ms after the fault.
Feeling: confidence 5/5, very relieved. The wave band is 0.998 and the grid error is 2.4 ms.
Next: done; write feedback.
BLOCK DONE