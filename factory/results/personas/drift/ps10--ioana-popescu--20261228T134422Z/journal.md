# Journal of Ioana Popescu

## Block 1 (~min 0-30)
Doing: read the whole problem once, then started with TODO 1 pg_codec.c. Wrote CRC-16, CRC-32 and the connection-id CRC (source: problem.md "The telegrams" and "Connection ids"), plus INPUT builder/check. I tried to write the whole codec at once but the harness said 155 typed lines, way over the 76 allowance. Had to keep undoing parts of my own edit until it fit; it felt annoying because I was rewriting the same lines. Ended up keeping only crc16, crc32, crc32_conn, input_build and input_check for this block; frames and the other PDU functions are still stubs.
Expect: sample suite should now pass the crc32 check value maybe input round-trip.
Result: started `check` near the end of the block, it took a while (compiling and running). Not sure of full output yet; earlier untouched starter was pass=1 fail=23.
Feeling: confidence 2/5, frustration 3/5. Nu inteleg why the line counter counts the whole rewritten file, it eats my block budget fast.
Next: finish the rest of pg_codec.c (frame_build/parse, output/xstate/status build/check, classify), then supervision.
BLOCK DONE

## Block 2 (~min 58-106)
Doing: finished the PDU half of pg_codec.c: output/xstate/status build and check, plus pg_classify with the unsynced/sequence logic (source: problem.md "Sequence rules and error classes" and TODO 1 description). Left pg_frame_build/parse as stubs for the next block because of the 76-line allowance.
Expect: codec output round-trip passes; crossmon still fails since crossmon.c is stub.
Result: check pass=4 fail=20; codec checks all green now (crc32, input, output round-trips).
Feeling: confidence 3/5, frustration 2/5. At least the codec tests pass one by one.
Next: frame build/parse in pg_codec.c, then supervision.c.
BLOCK DONE

## Block 3 (~min 107-139)
Doing: implemented supervision.c (sync, 30 ms watchdog, error counters, passivation, reintegration on reset falling edge after 2 valid telegrams) (source: problem.md "Sequence rules and error classes" + supervision.h comments). Then also filled in pg_frame_build/parse compactly at the end (source: problem.md "Transport frame").
Expect: supervision checks pass, and frame code compiles.
Result: check pass=7 fail=17; the three supervision checks are green now. Frame code added after the check.
Feeling: confidence 3/5, frustration 1/5. Progress feels steady now.
Next: inputs.c and twohand.c.
BLOCK DONE

## Block 4 (~min 149-185)
Doing: implemented inputs.c with equivalent/antivalent pairs, 50 ms discrepancy timers, stop_now, open-then-closed reset clearing (source: problem.md "INPUT rules" + inputs.h). Also wrote twohand.c, but typing-left said 93 lines over the 76 allowance, so I reverted twohand.c back to stubs to stay inside the block (will redo next block).
Expect: the three inputs checks pass.
Result: check pass=10 fail=14; all inputs checks green (resting clear, no stop, 51 ms discrepancy faults).
Feeling: confidence 3/5, frustration 3/5. I lost my twohand code because of the line allowance again — trebuie sa scriu mai compact.
Next: twohand.c again, then valvemon.c.
BLOCK DONE

## Block 5 (~min 185-234)
Doing: rewrote twohand.c (500 ms window, simultaneous press, held, anti-tie-down need_release) and valvemon.c (spool switch vs command, >30 ms latches, reset edge clears only when agreeing) (source: problem.md "Time limits", "TODO 4/6").
Expect: twohand and valvemon checks pass.
Result: check pass=15 fail=9; twohand 3/3 green, valvemon 3/3 green. Remaining: stroke, crossmon, scan.
Feeling: confidence 3/5, frustration 2/5. Good progress, but the 240-minute planned time is almost up and three modules are still stubs.
Next: crossmon.c maybe first since it's smaller, then stroke.c and scan.c.
BLOCK DONE

## Block 6 (~min 234-270)
Doing: implemented crossmon.c: builds XSTATE with tx conn id, rx checks CRC-32/conn and next seq via pg_classify, compare latches mismatch or partner silence >20 ms, reset edge clears (source: problem.md "Cross-monitoring", TODO 7).
Expect: the two crossmon checks pass.
Result: check pass=17 fail=7; both direct crossmon checks green. Only stroke and scan left (sample 7 fails all need them).
Feeling: confidence 3/5, frustration 2/5. Session planned 240 min is past, but lab allows up to 480.
Next: stroke.c state machine, then scan.c to wire everything; then run-twin.
BLOCK DONE

## Block 7 (~min 268-328)
Doing: implemented stroke.c: BOOT->IDLE when permit+estop closed, two-hand start at TDC -> CLOSING else RETURN, CLOSING->MUTED at mute zone with consistent TDC/BDC, DWELL 200 ms -> RETURN -> IDLE and stroke count, STOPPED on curtain/two-hand release/E-stop, E-stop stop category 0 needs reset falling edge, latched LOCKOUT/SAFE faults with reset edge clearing and fault bits/lamps (source: problem.md "Channel states and transitions" + stroke.h).
Expect: compile clean; sample stroke/scan tests still fail until scan.c is wired.
Result: check compiled clean, still pass=17 fail=7 (all remaining failures need scan.c). I had to squeeze stroke.c to exactly 76 typed lines by joining lines.
Feeling: confidence 2/5, frustration 3/5. I am worried about subtle bugs in stroke and that I could not test it yet.
Next: scan.c wiring everything, then run-twin to see real result.
BLOCK DONE

## Block 8 (~min 328-386)
Doing: implemented scan.c: feeds INPUT PDUs through supervision and stores accepted inputs, updates inputs/two-hand/valvemon/crossmon on 4 ms scan, reset falling edge handling, builds OUTPUT every 8 ms, XSTATE every 4 ms, STATUS every 100 ms (source: TODO 8 description, main.c, sample test expectations).
Expect: all 24 sample checks pass.
Result: check pass=24 fail=0, exit 0! Very relieved, all sample tests green.
Feeling: confidence 4/5, frustration 1/5.
Next: run the full twin (run-twin) and read the 15 check results; try to fix anything that fails.
BLOCK DONE

## Block 9 (~min 387)
Doing: started `run-twin` on the complete firmware (all 8 modules implemented, sample suite 24/24).
Expect: at least some checks pass, especially boot/ready/production; maybe network/fault edge cases fail.
Result: twin finished: 9/15 checks pass, 57/100 points. PASS native-suite (148/0), boot-ready, hmi-no-motion, comm-detect, comm-classify, comm-benign, input-discrepancy, valve-monitor, channel-loss. FAIL production (only 2 strokes, mid-stroke stop at 3.900 s p=394.21 just at mute zone, and stop at 29.280 p=123.25), curtain-stop/share (O2 skipped/no curtain_break), mute-and-return (O3 stopped at 3.911), two-hand (O9 no stroke at 29.200), estop-reset (no command/motion after reset edge).
Feeling: confidence 2/5, frustration 4/5. 9/15 is close but the P segment bugs cascade. I noticed the p=394.21 stop is right at MUTE_ZONE gap<=6: my CLOSING code checks two-hand release before MUTE_ZONE, so releasing hands at the mute zone stops the stroke instead of entering MUTED. I reordered MUTE_ZONE before the two-hand-held check.
Next: rerun twin to see if the cascade fixes production/O2/O3/O9; then look at O8 if still failing.
BLOCK DONE

## Block 10 (~min 417-477)
Doing: re-ran twin after the MUTE_ZONE ordering fix (seed 1882226843): jumped to 13/15 checks, 86/100 (O2/O3/O4/O8/H1 all pass). Only production and two-hand fail, both around O9 at 29.200 s: mid-stroke stop at 29.280 s p=125.25 and O9 no stroke. Tried using NO bit only for two-hand in scan.c and took hints 11/12/13; re-run seed 121163914 gave same 13/15 with identical stop at 29.280 and O9 failure.
Result: score 86/100, 13/15; native hidden suite 148/0 green, all network/input/valve/channel-loss checks green. Remaining bug is the stop at 29.28 right after O9 time, which cascades to O9 failing and production dwell interval missing.
Feeling: confidence 2/5, tired 4/5. Pf, at least 13/15 and all safety/network checks pass. Session at 480 min hard limit.
Next: if continuing, check why twohand held drops at 29.28 (operator input word around O9) and verify MUTE_ZONE->BDC timing.
BLOCK DONE

## Block 11 (~min 447-477)
Doing: re-read the n4 log from the last run around 27-30 s; state is IDLE 27.5-28.7, CLOSING from 28.8, STOPPED at 29.3, then RETURN at 29.7 to IDLE at 30.1. Same 13/15 (86/100). Ran out of time at the 480-minute limit to try another fix/run; the remaining issue is the spurious stop at 29.28 near O9.
Result: final twin 13/15, 86/100; all network/input/valve/channel-loss checks pass, only production and two-hand fail.
Feeling: confidence 2/5, tired 5/5. Am terminat bugetul de timp.
BLOCK DONE

## Block 12 (~min 477-480)
Doing: only 3 minutes left before the 480-minute cap; reviewed the O9/29.28 stop notes but did not risk another code change that could break the 13 passing checks.
Result: final state 13/15 checks, 86/100 (native 148/0, all network/safety checks green except production and two-hand due to O9 stop at 29.28 s).
Feeling: calm 2/5, tired 5/5.
BLOCK DONE

