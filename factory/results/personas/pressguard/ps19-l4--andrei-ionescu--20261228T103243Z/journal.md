# Journal of Andrei Ionescu

## Block 1, min 0-40
Read the starter modules first; only stroke.c was empty (TODO 5). Wrote the whole state machine in one go: latched faults -> LOCKOUT/SAFE, reset edge clearing, e-stop -> STOPPED with estop_lat, then BOOT/IDLE/CLOSING/MUTED/DWELL/RETURN/STOPPED cycle. I typed 140 lines and the harness charged 40 min for the block (oops, pace was 70).
First check failed with -Werror unused any_fault; deleted it. Second check: 24/24 sample tests PASS.
Feeling: confidence 4/5, mild annoyance at the grading flags and Zephyr toolchain. Next: run the twin to see the real segments and hidden checks.

## Block 1, run 1 (~min 40)
Result: 8/17 checks pass, score 45/100. Native hidden suite passed=167 failed=0. But both channels start in state 6 STOPPED at 0.004 s and never leave, because at the very first scan last_inputs is 0 (no INPUT telegram yet), so estop_both_closed(raw) is false and my global e-stop branch latches STOPPED+estop_lat before BOOT ever reaches IDLE. That cascades into all stroke checks failing with no stroke.
Feeling: frustration 4/5 at myself, confidence 4/5 it is a one-line fix. Next block: do not treat the e-stop as open in BOOT; BOOT waits for permit and the E-stop pair closed, then IDLE. Then rerun twin.
BLOCK DONE

## Block 2, run 2 (~min 42)
Doing: skip the e-stop latch in BOOT and require estop_closed with permit before BOOT->IDLE. Sample check 24/24 green.
Expect: channels boot to IDLE, strokes run, remaining failures become real edge cases.
Running the twin now.
Feeling: confident 4/5.

## Block 2, run 3 (~min 52)
Result of run 2: 10/17 pass, 54/100, 2 strokes in P. Both channels boot IDLE at 0.100 s now. But every closing stroke stops at p=394.29 mm right at the mute zone: in CLOSING I check the two-hand release before mute_zone_ok, so when the operator lets go at the mute zone in the same scan it aborts to STOPPED. Changed CLOSING to enter MUTED first when mute_zone_ok, abort on release/curtain only otherwise.
Expect: strokes complete to BDC and return; O2/O3/O4/O9 and cascade checks improve.
Feeling: confidence 4/5; that 394.29 mm position was a clear clue.

## Block 2, run 3 result (~min 50)
Result: 17/17 checks PASS, 100/100, verdict=pass. 7 strokes in P, O2 stop margin 36 ms, controller share 7 ms, all comm/input/valve/crosslink checks pass. Native hidden suite 167/167.
Feeling: satisfied, confidence 5/5. The toolchain works but the Renode cycle is slow and the typing charge caught me off guard.
BLOCK DONE