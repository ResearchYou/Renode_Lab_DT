# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, mostly looking at examples. This is C firmware, first time for me. The examples say address/type/len/payload/crc16. `frame.c` is just stubs returning 0/-1. There is a worked CRC "123456789 -> 0x29B1" and frame example `0f 01 04 00 01 e2 40 be a5`. I don't really know CRC but the polynomial 0x1021 and start 0xFFFF are written there. Let me try to write the CRC loop with trial and error, and frame_parse from the length/CRC rule.

## Block 1, check 1 (~min 10)
Wrote `crc16_ccitt_false` bit loop and `frame_parse` checks length/CRC. `check` says tests: 9 cases, 0 failed. Nice, host suite green. It billed me 40 lines so this block counts 40 minutes.

## Block 1, run 1 (~min 15)
Submitted untouched control loop with new frame.c. Result: 22/34, 13/17 checks. All the old level 1 stuff still green. Fails:
- corridor grid: MAIN green ~0.4..2.2 s off offsets on all controllers
- green wave: 0 bands
- holdover silence: still off grid
- fail-safe flash: 0 flashes after fault
I get the picture: control.c still only runs the local plan and never reads the bus or fault. Feeling: confidence 3/5, a bit annoyed it's 40 lines just for frame.c. Next block: I need to make control.c listen to SYNC frames and align MAIN green, and handle fault. Need to read how `uv_bus_get` gives bytes and the frames arrive together. Also I should check what the fault line events look like. Might take a hint about the grid alignment.

## Block 2, run 2 (~min 60)
Tried to add bus parsing, SYNC tracking, grid alignment and fault flashing to control.c. Crammed into 40 lines by smooshing statements together. My idea from problem.md section 4: on SYNC keep corridor time + local time, compute corridor_phase and wait in all-red until near 0, and on fault flash yellow until RESET. Also shorten CROSS green a bit when late to keep the cycle on grid. Expect grid/wave/holdover/failsafe to maybe go green; could be off-by-one bugs. Feeling: 2/5 confident, 4/5 tired of line limits.
Result: 26/34! Grid, holdover, failsafe now PASS. But cycle-split and slew-limit broke: some cycles lasted ~17567 ms = almost double 8785. Green wave says no MAIN green at arrival (because those controllers were stuck waiting all-red a whole extra cycle). Looks like when all-red ends just AFTER the grid zero by a few ms, my code waits for the NEXT zero (a whole cycle) instead of accepting being a couple ms late. The 5 ms tolerance exists for that. At 12.05 s controller 3 also had it, maybe right after start/early sync jump.
Feeling: confidence 4/5, glad 3 checks fixed in one shot, but annoyed at double-cycle bug.
Next: accept small positive error at head of CROSS->MAIN (up to ~5 ms, since grid tolerance is 5 ms), keep shortening CROSS next cycle; only WAIT_ALIGN before first green needs strict. That should fix cycle, slew and green-wave together.

## Block 3, run 3 (~min 85)
Changed the all-red -> MAIN gate to accept perr from -3 to +4 ms (grid tolerance is 5 ms) so a few ms late doesn't wait a whole cycle. Startup WAIT_ALIGN still strict. Expect cycle-split, slew-limit and green-wave to go green. Feeling: confidence 4/5.
Result: 30/34! cycle-split and slew-limit fixed. Only green-wave fails: "green band starts 1.4 ms after the platoon", limit 0 ms. Grid off by up to 4.7 ms because I let MAIN start late. The problem says offsets have a 2 ms lead (WAVE_LEAD_MS), so starting late eats the lead. Fix: only shorten when perr>0 (even 0.1 ms), start first green only at perr -2..0 rather than up to +2, and keep late acceptance to +2.
Feeling: confidence 4/5, so close (30/34).
Result run4: green-wave PASS! But broke bus-filter (controller 0 no MAIN green for ~18 s), grid/holdover off by 5.2 ms on controller 1. I think during the silence my local clock drifts (~300 ppm * several s = few ms), so I missed the grid and waited a full extra cycle; and the 5.2 ms is drift too. Idea: estimate crystal rate from SYNC history (corridor ms vs local ms from first SYNC), then extrapolate during silence with that rate. Keep base at first SYNC so quantization shrinks over time. Let me add rate_ppm and run again.
Result run5: 30/34 again. bus-filter, grid, holdover fixed! Only green-wave fails now: band starts 2.4 ms after platoon, my MAIN greens still start up to 4 ms late. Two bugs I can see: (1) I stored one `rxt` timestamp for the last byte drained, so if two frames arrive together, SYNC gets the wrong arrival time; need per-byte timestamps; (2) I never lengthen/shorten CROSS for the known crystal rate, I only react to positive error, and I accept starts up to +1/+2 ms late. Fix: per-byte timestamp array, pre-compensate cross_ms by rate_ppm, and only accept perr from -3 to +1 (early/slightly late).
Feeling: confidence 4/5.
Result run6: 34/34 pass! Green wave now 0.999 band. Fixed timestamp for SYNC frame and pre-compensated cross green for crystal rate.
Feeling: tired but happy, 5/5. Done.

BLOCK DONE