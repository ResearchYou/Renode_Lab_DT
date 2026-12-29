# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once from top to bottom, then the headers and the given modules. Level 3: I have to write `inputs.c` (TODO 3) and `pg_scan()` in `scan.c` (TODO 8), about 200 lines. The other modules are complete. The spec is long and a lot of it is new to me (CRC, discrepancy pairs, cross-monitor). First, like the "Where to start" section says, let me run the sample suite to see what fails before touching anything.

Result of first check: 16 pass, 8 fail. All 3 inputs checks fail, plus the scan/stroke checks. That matches the TODOs.

## Block 1, after check (~min 30)
Doing: rewrote `inputs.c` with the equivalent ESTOP/OSSD pairs (both contacts needed, disagreement is one open), antivalent two-hand pairs (disagreement is NO and NC both closed), a 50 ms discrepancy timer that faults only when longer than 50 ms, stop_now immediately when ESTOP/OSSD is not both closed, and the open-then-closed recovery before a RESET falling edge clears a latched fault. I tried to keep the file short because the editing budget counts typed lines.
Expect: the three inputs checks pass.
Result: `check` shows all inputs checks pass (resting clear, no stop, 51 ms fault). The 5 remaining fails are all pg_scan/stroke/crossmon/valve-monitor, which need pg_scan.
Feeling: confidence 3/5, a bit worried about the long spec and the hidden tests for the reset clearing order. Frustration 2/5 (the line budget made me squash the code).
Next: write pg_scan() in scan.c.

BLOCK DONE

## Block 2, after check and run (~min 72)
Doing: wrote `pg_scan()` in `scan.c`: poll the watchdog, call `pg_inputs_update`, take the two-hand pressed bits from NO closed and NC open, feed `pg_twohand_update`, detect the RESET falling edge and pass it to inputs/supervision/crossmon/valvemon, arm and feed the valve monitor with the previous scan's down command, fill `struct pg_stroke_in` (blocking a two-hand start when the partner's XSTATE says LOCKOUT or SAFE), step the stroke machine, build the OUTPUT word, let the cross-monitor compare, and save the last output.
Expect: the 5 remaining sample failures go green.
Result: `check` SUMMARY pass=24 fail=0. All sample checks pass!
Then I ran the twin even though I was a bit scared of the full test. Output: LAB_RESULT scenario=pressguard variant=level3 passed=1 score=100/100 checks=17/17 verdict=pass. All 17 checks passed on the first full run (native-suite 167/0, P 7 strokes, O2 margin 36 ms, controller share 7 ms).
Feeling: confidence 5/5, relief 5/5. Surprised it all worked first time; I double-checked that `comm-classify`, `input-discrepancy`, `valve-monitor`, `channel-loss` and `crosslink-reject` are all PASS.
Next: finished! I should write feedback.json when the harness asks.

BLOCK DONE