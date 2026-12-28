# Journal of Cristian Neagu

## Block 1, start (~min 0)
Doing: looked at problem.md fast and the given stroke.c/scan.c/tests. Only TODO is pg_stroke_step(). Going to write the state machine straight from the spec table, copy the latch pattern I'd use in TS/Go.
Expect: native sample stroke checks should pass; will run run-twin after.
Feeling: confidence 3/5, energy 4/5 (2am pizza).
Next: edit stroke.c and run the sample suite.

## Block 1, after check (~min 32)
Doing: wrote pg_stroke_step with latches, reset edge, e-stop, cycle and stops. Had to compress to fit typing allowance.
Result: check pass=24 fail=0, all sample green.
Feeling: confidence 4/5, glad the loop is fast. Still worried hidden tests and full plant logs.
Next: run the twin to see the 17 checks.

## Block 1, after run 1 (~min 35)
Doing: fixed boot: at 0.004s state was STOPPED because raw inputs are 0 before first telegram and I latched e-stop in BOOT. Now BOOT waits for permit + estop closed before going IDLE, no e-stop latch in BOOT.
Expect: boot-ready and production/estop/input checks start showing real events.
Feeling: confidence 3/5, should have spotted that boot had no inputs yet. Native 167 hidden tests all passed though.
Next: rerun twin.

## Block 1, after run 2 (~min 38)
Doing: saw ram stopping at p=394.29 exactly at mute zone edge. Operator releases buttons as MUTE_ZONE turns on, and I checked button release before mute_zone_ok, so CLOSING aborted instead of entering MUTED. Swapped the order: MUTE_ZONE -> MUTED first.
Expect: full strokes, O2/O3/O4/O7/O9 and E faults all show up, maybe 100%.
Feeling: confidence 4/5, probably one-line ordering bug.
Next: rerun twin.

## Block 1, after run 3 (~min 45)
Doing: swapped the CLOSING check order so MUTE_ZONE enters MUTED before checking button release.
Result: LAB_RESULT passed=1 score=100/100 checks=17/17 verdict=pass. 7 strokes in P, 2 in E, all checks green including hidden native suite 167 passed.
Feeling: confidence 5/5, very happy. Total was 3 twin runs and 1 check. The quick native check loop helped; twin wait is the main annoyance.
Next: none, session passed.

BLOCK DONE

