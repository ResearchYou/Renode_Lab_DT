# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read all the starter files first, then skimmed problem.md. Level 1 seq.c/plan.c look done; frame.c is a stub; control.c is level-1 only. This looks like the usual Zephyr/Renode lab but I have not used either before; the harness hides most of it so it is just C. Plan: implement CRC/frame parser and rewrite control.c with a corridor clock tracked from SYNC, slew-limited, WAIT_ALIGN grid start, fault flash + RESET, filtering bad/foreign frames. I will write a big chunk before the first run, as usual.
Update: wrote frame.c (CRC + frame_parse) and a level-2 control.c, but the block typing allowance counted the whole rewritten control.c and went over 140; reverted control.c to starter and will carry the level-2 rewrite to block 2. Running check now for the host tests with only frame.c changed.
Result: check passed, 9 cases 0 failed; CRC-16/CCITT-FALSE and frame_parse build fine.
Feeling: confidence 4/5, frustration 2/5. Annoyed that the block typing counter charged the whole rewrite; I have to baby-step a big file rewrite. Zephyr/Renode is hidden enough that this is just C, like STM32 work.
Next: block 2 write the level-2 control.c (corridor clock, slew from SYNC, WAIT_ALIGN, fault/RESET).
BLOCK DONE

## Block 2, start (~min 20)
Doing: writing the level-2 control.c compactly to stay under the typing allowance. Corridor clock in Q16 fixed point, snap to first SYNC before first MAIN, then slew_ppm from SYNC error; MAIN starts on grid via PH_WAIT_ALIGN with exact deadlines; accept SYNC/RESET only from broadcast or 0x10+node with good CRC; fault latches PH_FAIL_FLASH until RESET.
Expect: build and host-tests pass; first twin run should show bus/filter and startup behavior, grid may need tuning from report.
Feeling: confidence 3/5, frustration 2/5. The timing math is clear but I am paying for the tool's line counting.
Check: native sample tests still 9/9 (they do not compile control.c). Running run-twin now, run 1 of 12.
Run 1 result: PASS 34/34, all 17 checks green. Grid off 2.01 ms, cycle change 2.40 ms, green wave band 0.999, holdover off 1.20 ms, fault flash 0.8 ms. First twin run passed.
Feeling: confidence 5/5, frustration 1/5. Honestly surprised it went through clean first try; the only annoyance was the typing counter charging a full file rewrite by physical lines. The Zephyr/Renode layer was invisible here, which made it feel like plain bare-metal C with a simulator. In industry I would still want a debugger/memory view and a way to run a single step rather than a 154 s full-twin run; and I would never count typed lines this way.
Next: session passed; write feedback.json.
BLOCK DONE

