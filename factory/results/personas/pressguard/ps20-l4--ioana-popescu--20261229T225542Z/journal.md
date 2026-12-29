# Journal of Ioana Popescu

## Block 1 (~min 0-40)
Doing: Read problem.md and the given modules (twohand, inputs, valvemon, crossmon, scan, sample tests). Implemented TODO 5 in `stroke.c`: fault latches, LOCKOUT/SAFE with reset edge, e-stop to STOPPED, and the cycle BOOT -> IDLE -> CLOSING -> MUTED -> DWELL -> RETURN -> IDLE, plus STOPPED recovery and aborts.
Expect: the sample suite stroke checks to pass.
Result: first `check` showed 19/24, then my edit failed to compile with `-Werror` warnings (misleading indentation, unused `any_fault`). After fixing those, 21/24 passed but the stroke never left STOPPED. I added temporary prints in the test and saw `raw=0eaf` but state 6 and `estop_lat=1`. Nu inteleg why, because bits 0 and 1 were both set. Then I spotted my mistake: I declared `bool raw = in->inputs;` instead of `uint16_t raw`, so all the bit tests and masks were destroyed. Fixed it to `uint16_t`, but I had already used all 6 `check` calls in this block, so I could not rerun yet.
Feeling: confidence 2/5, frustration 3/5. The bit-mask bug was silly; I should have copied the type from the starter helpers.
Next: next block, run `check` on the fix and see if the normal cycle and e-stop tests pass, then run the twin.

## Block 2 (~min 40)
Doing: Ran `check` on the `uint16_t raw` fix.
Result: all 24 sample checks PASS (SUMMARY pass=24 fail=0).
Feeling: confidence 4/5, relief 5/5. Finally the cycle and e-stop tests are green.
Next: run the twin to see the full P/N/E checks.

## Block 2, twin run 1 (~min 55)
Doing: Ran the twin. Hidden native suite passed 167/167 on host and board, comm checks passed, but boot failed: first STATUS state=6 (STOPPED) at 0.004 s and no strokes in P.
Result: realized two problems: (1) before the first valid INPUT telegram `raw` is 0, so in BOOT the e-stop looked open and latched STOPPED forever; (2) in CLOSING I checked button release before MUTE_ZONE, so when the operator releases in the mute zone the same scan aborted at p=394.29 mm instead of entering MUTED. Fixed both: skip the e-stop check in BOOT, and check `mute_zone_ok` before the CLOSING abort. Re-ran sample check: 24/24 PASS.
Feeling: confidence 3/5, still worried about the input-fault and valve-fault checks.
Next: run the twin again.

## Block 2, twin run 2 (~min 60)
Doing: Ran the twin together with the two fixes.
Result: 17/17 checks PASS, 100/100 points, hidden native suite 167/167 on host and board, 7 strokes in P, all P/N/E checks green.
Feeling: confidence 5/5, relief 5/5. The boot transient and the mute-zone release order were exactly the two things I had missed.
Next: done, session passed.

BLOCK DONE