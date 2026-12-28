# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading: problem.md, LEVEL.md, pressguard.h, stroke.h, scan.c, inputs.c, twohand.c, valvemon.c, crossmon.c, supervision.c, test_sample.c.
Notes: level 4, only pg_stroke_step in stroke.c is open. States 0..8. Transitions:
- BOOT(0) -> IDLE(1) if permit && E-stop pair both closed; no reset.
- IDLE(1): twohand_start && TDC -> CLOSING(2); twohand_start && !TDC -> RETURN(5), no stroke count.
- CLOSING(2): MUTE_ZONE && !(TDC&&BDC) -> MUTED(3); else curtain break or !twohand_held -> STOPPED(6) abort.
- MUTED(3): BDC -> DWELL(4), set dwell_t0=now; curtain/release ignored.
- DWELL(4): now-dwell_t0 >= 200 ms -> RETURN(5), return_from_cycle=true.
- RETURN(5): TDC -> IDLE(1); strokes++ only if return_from_cycle.
- STOPPED(6): aborted -> IDLE once both released or on next start -> RETURN; E-stop -> wait reset falling edge with E-stop closed -> IDLE.
- LOCKOUT(7): input discrepancy or valve fault latched; SAFE(8): comm or partner fault; reset falling edge clears when underlying fault is clear; LOCKOUT wins over SAFE.
- Emergency stop in every state except LOCKOUT/SAFE: valves off same scan, STOPPED, estop_lat until reset edge with E-stop closed.
Concerns/ambiguities noted: PDU/TDC/BDC/OSSD/NC/NO explained in glossary; "leave MUTED earlier" sentence unclear but production check says stay MUTED until BDC. Time budget: 30 lines pace, 60 hard. I will start with the fault latching and normal cycle, then run check.

## Block 1, check 1 (after writing pg_stroke_step)
Doing: wrote the state machine: fault latching with reset-edge clearing, LOCKOUT over SAFE, e-stop STOPPED latch, normal cycle BOOT/IDLE/CLOSING/MUTED/DWELL/RETURN/STOPPED.
Expect: normal cycle + O8 checks go green.
Result: sample suite 24/24 PASS (check-02.log). Typing 38 lines = 25.3 min this block.
Feeling: confidence 4/5; surprised the whole sample suite passed first time. Still unsure about hidden edge cases like BOOT with no INPUT yet.

## Block 1, run 1
Doing: ran full twin (seed 507538355).
Expect: maybe all checks pass.
Result: 9/17, score 50/100. Boot-ready failed: first STATUS state=6 at 0.004 s. At power-on before the first valid INPUT, raw=0 so my generic e-stop check fired already in BOOT and latched STOPPED. That skipped O2 and later operator events (only 1 stroke in P).
Feeling: confidence 2/5, frustration 2/5; the log message "first status state=6 at 0.004 s" was a clear clue once I compared with the rule BOOT -> IDLE once communication is permitted and E-stop pair is closed.
Next: exclude BOOT from the immediate e-stop check so BOOT just waits for permit && E-stop closed.

## Block 1, run 2 (~min 46)
Doing: changed one line in the e-stop condition to skip PG_ST_BOOT.
Expect: boot-ready passes and operator sequence works.
Result: 17/17 PASS, 100/100, task=15/15. 7 strokes in P, O2 stop 14.75 mm with 36 ms margin, controller share 7.0 ms, dwell 220.0 ms. Seed 1444557252.
Feeling: confidence 5/5, very relieved. The one ambiguity I note for the course: the statement says e-stop applies "in every state except LOCKOUT and SAFE", which literally includes BOOT and conflicts with the zeroed input word before the first INPUT telegram; excluding BOOT matched the intended boot-ready behavior.
BLOCK DONE

