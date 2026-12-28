# Journal of Ana Georgescu

## Block 1, before check (~min 36)
Read problem and all headers/given modules once. Wrote inputs.c (equivalent/antivalent pairs, 50 ms discrepancy, reset edge recovery) and pg_scan() (watchdog poll, inputs, reset edge to all fault modules, valve monitor armed with previous command, two-hand with partner LOCKOUT/SAFE suppression, stroke, outputs, crossmon compare). I typed more than the 80-line pace (145 lines), so this block is charged 36 min.
Expect: sample suite mostly green; if anything fails, likely scan ordering or partner suppression.
Result: check 24/24 PASS. Good; the module interfaces behave as expected.
Feeling: confidence 4/5, frustration 1/5. Sample suite is clean, but the real questions are the seed-driven fault timings and the scope of the hidden native suite.
Next: run the full twin to see the 17 graded checks before changing anything.

## Block 1, after run-1 (seed 714249449)
Result: 15/17 checks, 89/100. E3 failed (ram not closing after E2 reset) and X1 failed (ram not closing at 13.492; F4 passivated B's output just before).
Diagnosis:
- inputs.c: I cleared cleared_closed when a pair was seen open again, so a reset edge arriving while the two-hand buttons were released lost the "seen open then closed" recovery order. Keep cleared_open/cleared_closed latched once achieved until the fault clears.
- valvemon.c's since_ms is only set on command change in the given module; for a spool switch that briefly disagrees long after the command change (F4 passivating B's valve), it latched immediately. I maintain since_ms on agreement in scan so the 30 ms limit runs from the start of disagreement.
Also simplified partner LOCKOUT/SAFE start suppression.
Expect: E3 and X1 pass; 17/17.
Result: check 24/24, twin run-2 17/17 checks, 100/100. Both E3 and X1 fixed; native host suite 167/167 on board too.
Feeling: confidence 5/5, satisfaction high. The two failures were both recovery/hardware-detail issues, not the core safety logic.
Mentor notes:
- The placeholder "valve monitor" module has a sharp edge: since_ms is only set on command change, so a spool switch that briefly disagrees long after the command changed latches LOCKOUT immediately unless pg_scan refreshes since_ms on agreement. This bit us when an OUTPUT-connection fault made the IO block briefly passivate the valve during a closing stroke. Students will struggle here; worth explaining in the lab notes.
- Discrepancy recovery must remember the open-then-valid-closed sequence until the RESET edge even if the pair changes again (e.g. two-hand buttons released before reset). Easy trap in inputs.c.
- Overall the scenario is realistic in its timing and failure modes; Renode was stable, seeds varied correctly, and the hidden native suite matched the board answers.
BLOCK DONE

