# Journal of Cristian Neagu

## Block 1, run 1 (start ~min 0)
Done: read problem.md and the headers/code fast, wrote pg_stroke_step in stroke.c (fault latches, reset edge, e-stop, BOOT/IDLE/CLOSING/MUTED/DWELL/RETURN/STOPPED). Test sample: 24/24 PASS.
Expect: full twin mostly green on normal cycle/estop/mute; maybe some edge checks red (fault priority, valve monitor, two-hand).
Feeling: confidence 4/5, frustration 1/5. Good, compiler clean on second try.
Next: run twin and fix the first red check.

## Block 1, run 2
Result of run 1: 9/17 checks, 50/100. First red: boot-ready, both channels state=6 (STOPPED) from 0.004 s, so the raw input word being 0 at boot tripped the emergency stop. Also only 1 stroke, O2 skipped, E1/E3 no closing stroke.
Change: in BOOT ignore the E-stop contacts until permit is set (no valid telegrams yet). Expect boot-ready, production and O2/O3/O4 start working; then look at whatever is still red.
Feeling: confidence 3/5, frustration 2/5. Annoying boot ordering bug, quick fix.

## Block 1, run 3 (after run 2)
Result: 17/17 checks PASS, 100/100 points, 7 strokes in P, 3 strokes in E, all faults/bounds green. No further changes needed.
Feeling: confidence 5/5, frustration 1/5. Done in two runs; fast loop, report easy to skim.
BLOCK DONE