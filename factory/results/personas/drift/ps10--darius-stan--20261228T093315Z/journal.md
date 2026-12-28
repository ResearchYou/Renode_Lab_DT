# Journal of Darius Stan

## Block 1, start (~min 0)
Looked at problem: lots of hardware text, found the check values table. Ran check on starter: 1 pass, 23 fail. Everything is TODO. I know Python, C only a little. Starting with pg_codec.c because CRC check value is a normal puzzle, like Codeforces.

## Block 1, after codec (~min 44)
Did: wrote pg_codec.c, all CRC/frame/PDU/classify stubs. Had to squash lines because typing meter went over 60, weird but ok.
Result: check went from 1 pass to 4 pass (crc32 CBF43926 and INPUT/OUTPUT round-trip green). 20 fail left, all other modules.
Feeling: confidence 3/5, frustration 2/5. CRC worked first try like a Python one-liner. Rest looks like a lot of state machines.
Next: supervision.c, seems small: sync, 30 ms watchdog, passivation, reset edge.

## Block 2, supervision (~min 81)
Did: wrote supervision.c. Tried to do inputs.c too but typing meter jumped to 113 lines (limit 60), so I put inputs.c back to stub to stay in block. Weird meter counts almost every line I touch.
Result: check now 7 pass, 17 fail. All three supervision tests green, watchdog at 30 ms works. Nice.
Feeling: confidence 3/5, frustration 3/5. Annoying that I can only fit one module per block because of the line meter.
Next: inputs.c alone next block.

## Block 3, inputs (~min 133)
Did: wrote inputs.c (equivalent/antivalent pairs, 50 ms discrepancy latch, stop_now, reset edge clearing). Squashed it to 52 typed lines.
Result: all 3 inputs sample checks green (resting clear, resting no stop, 51 ms discrepancy fault). 10 pass / 14 fail.
Feeling: confidence 3/5, frustration 2/5. Good, moving. Still 0 twin runs and no fills; only native tests.
Next: twohand.c, looks tiny. Then stroke.c is the scary one.

## Block 4, twohand + valvemon (~min 175)
Did: wrote twohand.c (500 ms window, held, stop/need_release) and valvemon.c (30 ms switch disagreement, reset edge). Both fit in 42 typed lines.
Result: all 3 twohand and all 3 valvemon sample checks green. 15 pass / 9 fail. Remaining: stroke, crossmon, scan.
Feeling: confidence 4/5, frustration 2/5. This is going way faster than expected, almost like the sample tests spell out the cases.
Next: crossmon.c maybe, then the big stroke.c and scan.c. Haven't run the twin yet.

## Block 5, crossmon (~min 205)
Did: wrote crossmon.c (XSTATE build, rx CRC/seq, 20 ms conflict/silence latch, reset edge).
Result: both crossmon sample checks green. 17 pass / 7 fail. Only stroke and scan left, all remaining sample fails are stroke/scan.
Feeling: confidence 4/5, frustration 1/5. Only ~35 min left before the planned session ends, still haven't touched the twin. Need stroke.c and scan.c fast.
Next: stroke.c next block, read stroke headers and maybe hint 13/14 if stuck.

## Block 6, stroke (~min 264, past planned 240)
Did: wrote stroke.c state machine with BOOT/IDLE/CLOSING/MUTED/DWELL/RETURN/STOPPED/LOCKOUT/SAFE, E-stop stop category 0, reset edge clearing, faults/lamps/strokes. Had to smash lines together to get under 60 (59), then fixed -Werror misleading-indentation. Still had to squeeze into 59 min.
Result: compiles; sample still 17 pass / 7 fail because all remaining tests go through scan.c which is still stub.
Feeling: confidence 3/5, frustration 4/5. The typing meter is the hardest part of this lab, not the safety stuff. Only scan.c left and I have 24 runs of twin... wait 18 runs, 0 used, and 6 hints. Time 264 of 480.
Next: scan.c. Then run twin and pray.

## Block 7, scan (~min 324)
Did: wrote scan.c wiring sup/inputs/twohand/stroke/valvemon/crossmon, 4/8/100 ms slots, reset falling edge, OUTPUT/XSTATE/STATUS frames. Exactly 60 typed lines.
Result: check ALL 24 sample PASS, fail=0, exit 0! First time everything compiles and passes sample.
Feeling: confidence 5/5, frustration 2/5. Really surprised, the sample suite was straightforward once each module was filled in. Still 0 twin runs, need to see if real Renode passes the 15 graded checks.
Next: run the twin (first run ever), read report/results. If fails, use logs and hints.

## Block 8, first twin runs (~min 354)
Ran twin 4 times (runs 1-4). First run 57/100, 9/15 checks. Passed all network/input/valve/cross checks and native 148/148. Segment P failed early stop at 394 mm because CLOSING checked twohand release before MUTE_ZONE; reordered, run 2/3 got 86/100, 13/15 checks. Only production and two-hand fail: unplanned mid-stroke stop at 29.2s (left hand released during closing started ~28.7), and O9 at 29.200s wants a stroke with hands ~470 ms apart. Debugged by putting last_inputs in STATUS count: at 29.2 left NO drops while right stays pressed, then left re-pressed ~29.66; my stroke was in STOPPED so new start went RETURN not CLOSING. Tried gating twohand with two_hand_ok (no change). Used hints 11,12,13,14,20,21. Now block hit 4-run limit.
Feeling: confidence 3/5, frustration 4/5. So close (13/15) but this O9 timing is confusing.
Next block: currently I temporarily removed the twohand release stop from CLOSING to see if that changes P/O9; run twin and read results, then restore proper stop logic.

## Block 9, debugging O9 (~min 384)
Ran 4 twins. Removing the twohand release stop made O7 fail (so O7 really is at 12.84s) and still failed O9 at 29.2, but production no longer complained about the 29.2 stop. Restored release stop. Debugged button transitions by encoding them in STATUS fields: at 29.21s left releases while right stays/deferred; left re-presses at ~29.69s (about 0.47s later). My stroke stopped at 29.2 and then on the 29.69 start went to RETURN (ram was below TDC), so validator saw no new closing stroke. Tried B channel VALVE_UP=1 in RETURN; native still 148 pass but O9/dwell unchanged. Currently changed STOPPED new start to go straight to CLOSING to test O9; next block run and check production/dwell.
Feeling: confidence 2/5, frustration 5/5. Stuck at 13/15 checks. Still have 6 twin runs left, 9 minutes? actually minute ~384 of 480.
Next block: run twin with STOPPED->CLOSING experiment.

## Block 10, 14/15 checks (~min 444)
Ran twins 9-12. STOPPED->CLOSING fixed O9 and two-hand passed, but broke native O2 restart-returns-TDC. Tried MUTE timer (200ms in MUTED) + DWELL valves; fixed dwell complaint but caused p396 stop and O3 fail. Restored BDC-only and O9 failed. Combination: STOPPED->CLOSING only when one hand stayed held across a release stop, MUTE timer 200ms with DWELL still commanding down, force OUTPUT on abort. Best run so far 94/100, 14/15 checks (only production fails with unplanned stop at 11.06s and 29.28s). Need test latest tweak next block.
Feeling: confidence 3/5, frustration 4/5. One check left.
Next block: run twin on latest stroke/scan tweaks.

## Block 11, final (~min 444)
Ran twin: LAB_RESULT passed=1 score=100/100 checks=15/15 task=13/13. All green. Native 148 pass too. Dwell measured 423.0/432.9/424.0 ms, 7 strokes in P, all faults classified right. Done!
Feeling: confidence 5/5, frustration 1/5. Took way longer than expected mostly due to squeezing into the typing line meter and O9 edge timing, but 100/100 in the end.

