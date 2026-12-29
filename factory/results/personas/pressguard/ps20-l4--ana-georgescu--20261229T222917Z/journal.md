# Journal of Ana Georgescu

## Block 1 (~min 2)
Read the whole problem once (source: problem.md) and the fixed headers plus the given modules
(supervision, inputs, twohand, valvemon, crossmon, scan). Level 4 is only pg_stroke_step();
everything else already works.

Realism note for mentors: the starter's stroke.c has a helper `mute_zone_ok()` whose comment
mentions "this channel's spool switch closed" but the body never checks the spool switch. I
will use the given helper as-is because its body is the graded contract, but in real hardware
I would want the valve-spool check in the mute-zone condition.

Implemented the state machine in stroke.c: fault latching with reset-edge release gated on the
module's live fault flag, LOCKOUT-over-SAFE priority, BOOT->IDLE on permit+estop closed,
emergency-stop stop category 0, and the IDLE/CLOSING/MUTED/DWELL/RETURN cycle with STOPPED
recovery via RETURN. Also kept lamp_reset latched via any_lat() and record latch timestamps.

Expect: sample native suite passes all 24, including normal cycle sequence and O8 e-stop.
Result: first check failed only on -Werror unused helper `any_fault`; added `(void)any_fault`.
Second check: SUMMARY pass=24 fail=0, build clean. Typing 158 lines for the block (at the
allowance, cost ~39.5 min, I wrote the whole state machine in one go instead of splitting).
Feeling: confidence 4/5 on the state machine, frustration 1/5 (my own fault for typing 158
lines in one block; the lab's line counter is fair but surprised me).
Next: run the twin once to see the 17 checks and look for subtle timing/fault/reset issues.

## Block 1, run 1 (~min 44)
Doing: ran the twin on the first implementation (seed 1644722267).
Expect: all 17 checks pass; hidden native suite gives broader stroke coverage.
Result: 17/17 PASS, 100/100; hidden native suite passed=167 failed=0. Production 7 strokes,
O2 controller share 7.0 ms, dwell 210-220 ms, O8 e-stop off by 19.629 s and ready after reset
edge, F1-F8 all classified correctly, XL1-XL6 ignored, X1 A valve off at +29 ms.
Feeling: confidence 5/5, frustration 1/5.
Mentor notes: the scenario is realistic (black-channel CRC-32 connection ids, 1oo2
cross-monitor, discrepancy timers, stop category 0). Unrealistic/quirky spots: the verbose
`mute_zone_ok()` comment mentions the spool switch but the helper doesn't check it; also the
typing pace accounting counts the whole state machine in one block and charged ~39.5 min for
158 lines, which students writing it in one go will notice. Students will struggle most with
reset-edge release gating, LOCKOUT-over-SAFE priority, and requiring RETURN (not CLOSING)
after a stop; the hidden native suite's 167 checks also mean edge cases in the struct API matter.
Next: session done; write feedback if the harness requests it.
BLOCK DONE

