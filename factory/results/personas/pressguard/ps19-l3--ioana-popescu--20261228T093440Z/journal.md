# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom once. Two TODOs at level 3: inputs.c and pg_scan() in scan.c. Read all the module headers and the given .c files (stroke.c, twohand.c, valvemon.c, crossmon.c, supervision.c, main.c). The structs are quite detailed so I can see what state each module keeps. Some parts of the spec are hard to parse (discrepancy clearing order, cross-monitor timing).
Plan: run the sample suite first to see what fails, then write inputs.c, then pg_scan().
Feeling: confidence 2/5, a bit nervous because the problem statement is long and this is alone without my lab partner.

## Block 1, after check 1 (~min 36)
Doing: ran the sample suite. 16 pass, 8 fail (inputs resting/fault, normal cycle, O8, scan crossmon, scan valvemon). Then started writing inputs.c: pair decoding for ESTOP/OSSD/TH, discrepancy timers, fault latching. I typed too many lines in one go (over the 50-line block allowance) so I had to revert pg_inputs_reset_edge and pg_inputs_clear/faulted/waiting_reset to their stubs and save them for next block.
Expect: next block I finish these functions and run check again.
Feeling: confidence 2/5, frustration 3/5. Nu inteleg why the typing budget counts my helper lines and blank lines weirdly; I wasted time reverting.
## Block 2, check 3 (~min 40 this block)
Doing: finished pg_inputs_reset_edge and clear/faulted/waiting_reset, then wrote pg_scan(): poll watchdog, update inputs, two-hand from the valid pressed bits, detect RESET falling edge and pass it to inputs/sup/crossmon/valvemon, arm and run valve monitor with previous scan's command, block two-hand start while partner state is LOCKOUT or SAFE, fill pg_stroke_in, step stroke, build OUTPUT bits, run cross-monitor compare, save last_outputs.
Expect: all 24 sample tests pass.
Result: SUMMARY pass=24 fail=0. Great.
Feeling: confidence 4/5, relief. Still need to see the real twin checks for timing/edge cases.
Next block: run the twin and read the validator details.
## Block 3, before run 1 (~min 0 this block)
Doing: sample suite is all green. Running the full twin for the first time to see all 17 checks.
Expect: maybe some fails on discrepancy clearing or timing; the sample suite does not cover the full 3 segments.
Feeling: confidence 3/5, nervous about waiting ~8 minutes for the run.

## Block 3, after run 1 (~min 20 this block)
Result: all 17 checks PASS, 100/100 points, seed 823724781. Native suite passed=167 failed=0. Strokes_P=7, curtain-share 7.0 ms both channels, comm-detect and classify all pass, E1-E3/D1/D2 pass, V1 pass, X1 pass, XL1-XL6 pass.
Feeling: confidence 5/5, very happy. I did not expect it to pass on the first full run; the module headers were detailed enough. Total time ~96 minutes, close to the 100 limit but finished.
Next: write feedback.json if asked.
BLOCK DONE