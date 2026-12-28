# Journal of Ioana Popescu

## Block 1, run 1 (~min 15)
Doing: read problem.md and the module headers, then wrote pg_stroke_step in stroke.c: the normal cycle plus e-stop, fault latches, LOCKOUT/SAFE and reset falling edge (source: problem.md "Channel states and transitions" and "The seventeen checks").
Expect: sample native suite passes all 24; full twin should boot IDLE, complete a few strokes, and maybe reveal edge cases.
Result: sample suite SUMMARY pass=24 fail=0. Running full twin now.
Feeling: confidence 3/5, anxious because I had to squeeze the code into long lines to stay within the typing allowance.
Next: read report.html and check details.
Result: native 167/167 passed and comm/HMI/crosslink checks passed, but both channels first report state=6 (STOPPED) at 0.004 s and never leave it, so no strokes run. I think my e-stop check fires in BOOT before the first INPUT telegram, because raw=0 reads as both E-stop contacts open. No mid-travel stop cause etc all follow from never starting.
Feeling: confidence 3/5, frustration 2/5; at least the validator tells me exactly what happened and I have a concrete fix for next block (ignore E-stop while still in BOOT before communication is permitted).
Next: patch the BOOT/e-stop condition and rerun the twin.

## Block 2, run 2 (~min 22)
Doing: in stroke.c only handle the open E-stop when we are not still in BOOT waiting for the first valid INPUT telegrams (source: run-01 report boot-ready failure).
Expect: both channels reach IDLE at boot, normal cycles and the stroke checks start running.
Feeling: confidence 3/5, still cautious; this is a small targeted fix.
Result: (pending run)
Next: run twin.

Result (run-02): boot-ready, estop-reset, valve-monitor, channel-loss now pass; 59/100. Remaining failures all look like stops at p=394.29 mm, exactly the mute-zone edge: the operator seems to release the buttons right as MUTE_ZONE turns on, and my CLOSING case checked button release before entering MUTED. O3 also stopped at the mute-zone break.
Feeling: confidence 3/5, a bit annoyed at myself; the spec says releasing stops the stroke before the mute zone, so MUTE_ZONE should win over button release.
Doing (still block 2): reordered the CLOSING checks: mute_zone_ok first, then curtain/buttons.
Expect: entering MUTED works, full cycles reach BDC, dwell, return, and the later operator events/D2/R1 run.
Result: PASS! All 17 checks passed, 100/100, 7 strokes in P, both channels IDLE at 0.100 s, O2 rest margin 36 ms, dwell 210-230 ms, E1-E3/D1/D2/R1 and V1/X1/XL all green.
Feeling: confidence 5/5, huge relief. The mute-zone ordering was the real bug; once MUTED was entered correctly everything else in my state machine fell into place. I learned from the spec that releasing the two-hand buttons is allowed at the mute zone, and that E-stop must not be judged before the first valid INPUT telegram after boot.
Next: write feedback.json.

BLOCK DONE

