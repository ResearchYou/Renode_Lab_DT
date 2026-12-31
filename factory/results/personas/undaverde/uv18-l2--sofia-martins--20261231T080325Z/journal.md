# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, corridor.h, cfg.h, main.c, rs485.c, seq.c, plan.c, control.c, frame.c, tests.
Notes on wording/abbreviations that are NOT defined or only loosely defined:
- RS-485: named as a bus, never explained; I only know UART.
- ppm: never spelled out ("parts per million" I assume from control theory).
- CRC / CRC-16/CCITT-FALSE: statement gives polynomial 0x1021, start 0xFFFF, no reflection, no final XOR, so I can implement it, but it never explains what a CRC is. I will trust the given recipe.
- "no reflection" and "final XOR" are jargon; I assume standard bitwise CRC (shift left, XOR 0x1021 when top bit 1).
- "preempt", "group", "node strap", "overlay" not explained; preempt frames are "level 3" so I ignore.
- "corridor grid", "phase error" I can map to maths: corridor_phase returns (t - offset) mod cycle, 0 = MAIN green start.

Equations written before coding:
- CRC recurrence: c0=0xFFFF; c_{k+1} = ((c_k XOR (byte<<8)) * x mod x^16) XOR (0x1021 if top bit else 0).
- frame: total length = 3 + payload_len + 2 = 5 + L. L in 0..16, so 5..21 bytes.
- CRC covers bytes [0 .. 3+L-1], i.e. addr,type,len,payload. Stored big-endian high byte first.

Plan for this block: implement frame.c (crc16_ccitt_false, frame_parse), then check with host tests (`check`).

## Block 1, check (~min 20)
Did: wrote frame.c from the statement's CRC recipe (bitwise, poly 0x1021, start 0xFFFF, no reflection/XOR) and frame_parse (length 5..21, payload len <=16, exactly len bytes, big-endian CRC over everything before it).
Expect: host test checks the "123456789" example and maybe the two worked frames.
Result: `check` says 9 cases, 0 failed. Good. Typing-left warned 36 lines of 60 allowance, block costs 24 min.
Next block: rewrite control.c for level 2. Design written out:
- software corridor clock corr_ns (nanoseconds), each local ms += 1000000 + ppm_ns; first valid SYNC sets it at once, later valid SYNCs give err = corr - (payload + now - t_rx), ppm = slew_ppm(round(err_ms)).
- silence > 2500 ms: set ppm = 0, keep corr running; on SYNC return just recompute ppm (no jump).
- MAIN green only when p = corridor_phase(corr_ms, offset[node], cycle) is ~0, waiting in PH_WAIT_ALIGN (all red) after PH_AR_CROSS or after start-up all red.
- bus: group bytes by timestamp, frame_parse, accept addr 0x0F or 0x10+node only; SYNC type 1 len 4, RESET type 5 len 1.
- fault: latch edge level 1, PH_FAIL_FLASH 50/50 ms; RESET to us clears latch -> PH_FLASH_START 1500 -> PH_ALLRED_START 500 -> wait align -> green.
Feeling: confidence 3/5 on the maths (corr clock + slew), 2/5 on the C plumbing for fault/bus timing. The statement is mostly clear but "within 5 ms" and "cycle changes by at most 6 ms" need me to be careful about tick granularity.
BLOCK DONE

## Block 2 (~min 64)
Did: added rx_group() to control.c: parses whole frames out of a timestamp-grouped byte buffer, ignores bad CRC/bad length (frame_parse) and wrong addresses, decodes big-endian SYNC time, sets corr clock at first SYNC, else ppm = slew_ppm(rounded phase error in ms); latches a RESET-seen flag for valid RESET frames to us. Also added the software corridor clock corr_ns advancing each local ms by 1000000+ppm ns, and bus draining in the main loop. Still have to wire fault latch, holdover timeout, reset restart, and the PH_WAIT_ALIGN grid alignment into the state machine.
Typing: first edit was 71 lines, over the 60 hard allowance; I compacted declarations/braces down to exactly 60. Block cost 40 min because 60 lines is twice the pace. Note for next blocks: prepare smaller edits; 30 lines is the pace.
Feeling: confidence 3/5. The clock correction maths is clean; the bus grouping relies on "the bytes of one frame arrive together", which I am taking literally.
Next: finish state machine next block.
BLOCK DONE

## Block 3, run 1 (~min 86)
Did: wired fault edge latch and holdover timeout (ppm=0 after 2500 ms silence); valid RESET in fault restarts PH_FLASH_START (1500 ms flash, 500 ms all-red); grid alignment: PH_WAIT_ALIGN entered after start-up all-red and after AR_CROSS when cp is not within 4 ms of 0, starts MAIN green when aligned; fail flash also uses 50 ms flash.
Expect: build passes; bus-filter, corridor-offset, green-wave, holdover, fail-safe hopefully pass; maybe pedestrian/timing issues.
Before run: host check still 9/9.
Result: score 21/34, 12/17 checks. PASS build, host-tests, trusted, run-completes, startup, conflict-free, phase-order, min-green, pedestrian, no-dark, bus-filter, fail-safe-flash. FAIL cycle-split (controller 3 cycle 13800.6 = missed one 6904 ms cycle), corridor-offset (controller 1 5.8 early, 2 5.2 early, 3 5.0 late), slew-limit (same missed cycle), green-wave (controller 3 no green at 45.227; band starts 0.5 ms after platoon), holdover (same 5.0 late).
Data from console: plan cycle=6904, main=1848, cross=4256, offsets=0,1343,3044,3799.
Diagnosis:
1) The phases sum exactly to the cycle: 1848+300+100+4256+300+100 = 6904. So there is NO spare all-red wait. My PH_WAIT_ALIGN + "aligned = cp<=4 or cp>=cycle-4" can miss: if the cycle ends at cp=5 (from tick rounding and clock rate correction), it waits a whole extra cycle. That explains controller 3.
2) My 4 ms early/late tolerance directly causes the 5.2-5.8 ms early starts: starting up to 4 ms early plus fractional tick ~1 ms = ~5 ms. Need to start within +/-1 ms of cp=0.
Fix idea (next block): drive the six normal phases directly from corridor phase cp (thresholds main, main+300, main+400, main+400+cross, main+700+cross) instead of accumulating elapsed local ms. Then every cycle is exactly the corridor cycle and each edge is within 1 ms of its grid point. In WAIT_ALIGN start when cp <= 1 or cp >= cycle-1 (within 1 ms). Pedestrian remaining-cross check uses cp. Keep seq_aspects as is.
Feeling: confidence 4/5. 12/17 checks passing on first twin run is encouraging; the failure pattern is consistent with my test tolerance choice and tick granularity.
BLOCK DONE

## Block 4, run 2 (~min 105)
Did: replaced elapsed-based normal phase advance with corridor-phase thresholds (cp<t1 G_MAIN, <t2 Y_MAIN, <t3 AR_MAIN, <t4 G_CROSS, <t5 Y_CROSS else AR_CROSS), with t1=main, t2=main+300, t3=main+400, t4=t3+cross, t5=t4+300. Pedestrian remaining-cross uses cp. WAIT_ALIGN tolerance tightened to cp<=1 or cp>=cycle-1. Fault/reset clears active.
Expect: every cycle exactly 6904 ms, MAIN green within ~1 ms of grid, slew cycle change ~0-1 ms, wave passes, silence passes.
Feeling: confidence 4/5; the equations say the cycle sum == plan cycle, so tying phases to cp removes all drift accumulation.
Result: PASS 34/34, 17/17 checks! MAIN green on grid off by 2.63 ms max (limit 5), cycle off by 1.2 ms, slew change 2.0 ms (limit 6), green wave band 1.000, holdover 2.60 ms, fail-safe 0.8 ms, pedestrian walk delay 0.465 cycles. The 5 previous failures all fixed, none broken.
Reflection on the lab: clear and well-specified once you parse the notation; the worked frames and the CRC recipe were enough even without knowing CRC beforehand. The hardest wording was the exact meaning of "slew_ppm" error sign and the grid alignment tolerance; the statement does say "the error is what your clock showed minus the time in the SYNC" which is precise. Undefined abbreviations I noted: RS-485, ppm, CRC/reflection/final XOR, preempt, strap, overlay. The hint ladder was not needed.
BLOCK DONE