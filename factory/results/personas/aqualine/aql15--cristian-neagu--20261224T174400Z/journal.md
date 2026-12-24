# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md checklist and control.c stubs. Four functions, all spelled out pretty clearly. Gonna paste in all four at once instead of messing around one by one — looks like standard hysteresis, PI clamp, latch timer, alarm bitmask. Expected: host tests pass, then one twin run.

## Block 1, run 1 (~min 55)
Doing: wrote all four functions in control.c (level hysteresis + overtemp stop, chlorine PI with clamp/anti-windup/fail-safe reset, turbidity latch with 2 s calm timer, alarm word + state). Had to trim the file twice because the block typing allowance was 150 changed lines and my first paste was 160 — annoying, the line counter counts the whole rewritten file.
Expected: host sample tests pass; twin either all green or maybe one edge check red.
Result: `check` passed all modbus + control sample tests. `run-twin` passed 43/43 points and all 27 checks on the first shot, including chlorine settled at 0.79 and every fault window. Feeling: happy, confidence 5/5, no frustration (except the typing-line allowance on a full-file rewrite).
Next: nothing, task done. Would've been nice if `check` didn't cost session time just for pasting the whole stub file.
BLOCK DONE