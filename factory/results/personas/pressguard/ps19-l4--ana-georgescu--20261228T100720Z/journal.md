# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md completely, then stroke.c/h, scan.c and the other given modules. Level 4 is only `pg_stroke_step()`.
Realism note for mentors: the starter is clean Zephyr-style C; the fault injection and watchdog budgets look plausible, though the 20 ms control share assumes the 4 ms scan plus 8 ms output slot. The given `mute_zone_ok()` ignores its `ch_b` argument even though its comment mentions the spool switch; I will use it as provided (position switches consistent = not TDC and BDC together).
Implemented the full state machine in `stroke.c`: latch input/comm/valve/partner faults, clear them only on the RESET falling edge when their module reports clear, LOCKOUT over SAFE, e-stop immediate to STOPPED latched until reset with E-stop pair closed, cycle IDLE/CLOSING/MUTED/DWELL(200 ms)/RETURN with stroke count only on a full cycle, aborts to STOPPED on curtain break or released button in CLOSING only, start below TDC returns first, STOPPED returns to IDLE on release or enters RETURN on start.
Sample suite passed 24/24 after removing an unused-function warning (used `any_fault()` in the fault gate). Twin run 1 (seed 1585304612): native suite 167/167 passed, N check suite mostly passed, but P and E failed with both channels stuck in state 6 STOPPED from 0.004 s, only 1 stroke and O2/E1/E3 "not shown". 
Diagnosis: at power-on `last_inputs` is 0 until the first valid INPUT telegram, so my e-stop check saw both E-stop contacts open while still in BOOT and latched `estop_lat`, requiring a reset. Spec says BOOT waits for communication permitted and E-stop closed with no reset needed. Fixed: only evaluate the emergency-stop latch in BOOT once `in->permit` is true.
Feeling: confidence 4/5, mild annoyance at my own edge-case (real hardware would also show open contacts before the first IO sample; boot state must ignore stale raw=0).
Next block: run the twin again and inspect any remaining failures.
BLOCK DONE

## Block 2, before run 2 (~min 33)
Doing: boot e-stop guard fixed so BOOT ignores raw=0 until permit; no other code change. Expect boot-ready IDLE within 2 s and all P/E operator events to show again; likely watch reset/fault edge cases and timing margins.
Feeling: confidence 4/5, focused.

## Block 2, after run 2 (~min 33+)
Result: all 17 checks PASS, score 100/100, native 167/167, seed 1696725718. P 7 strokes, O2/curtain-share 7 ms per channel, O8 reset timing good, N faults classified and bounded, E lockouts and channel loss good.
Mentor notes: realistic enough for a lab; the main trap is boot with raw=0 looking like an open E-stop, and the 20 ms control share is comfortable (7 ms) once scan/output slots are understood. Students will struggle mostly with reset-edge latch semantics and the difference between STOPPED after abort and STOPPED after E-stop, plus knowing that MUTED ignores curtain/button release. `mute_zone_ok()`'s unused ch_b and stale comment are minor API smell. No hints taken.
Feeling: satisfied, confidence 5/5. Ready to report.
BLOCK DONE