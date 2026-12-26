# Journal of Darius Stan

## Block 1, start (~min 0)
Read the problem statement (skimmed, looked at the examples and function list). It's a lot of text, but the 4 functions are basically direct translations of the rules. Wrote all four in control.c in one go: level hysteresis with static bool, chlorine PI with float integral and anti-windup, latching interlock with 2s calm timer, alarm bits from sched_alarms plus flags. Feels like writing Python with types.

First my file was too long (typing budget 60 lines/block), so I squashed everything into compact one-liners. `check`: test_modbus and all 5 control tests PASS. Cool.
Next: run the twin to see the verdict, then stop the block.

## Block 1, run 1 (~min 47)
Result: twin run PASSED everything — 47/47, all 12 control checks green. First submit AC, like Codeforces.
Feeling: confidence 5/5, happy. The statement was long but the checks list basically told me the code.
Next: nothing, done.

BLOCK DONE