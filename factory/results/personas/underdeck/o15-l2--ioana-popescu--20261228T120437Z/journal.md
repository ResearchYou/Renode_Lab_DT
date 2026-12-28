# Journal of Ioana Popescu

## Block 1, before check (~min 5)
Read problem.md from top to bottom once. health.c is the only file to write. I implemented the new-sample check, stuck (4 repeats) and missing (0.5 s) detectors, latched fault flags, a descent command that is -0.40 m/s high up and slows to -0.20 near the platform, and touchdown/disarm at -0.015 m during failsafe.
Expect: sample health tests pass.
Feeling: confidence 3/5, nervous about whether my detector logic matches the host tests.
Next: run check on the sample suite.

## Block 1, after check (~min 30)
Result: first compile failed only because vz_est was unused (added (void)vz_est). After that all 15 sample tests PASS, including stuck/missing/touchdown.
Feeling: confidence 4/5, relieved. A bit worried I typed 43 lines in one block so it took ~34 minutes.
Next: run the twin to see the real flight checks.

## Block 1, after run 1 (~min 38)
Result: run-twin passed all 16 checks, 30/30 points. Both flights detected the barometer fault (missing at 49.88 s, stuck at 49.86 s), landed around 55.2 s, touchdown speed ~0.21 m/s, no bounce. The descent command (-0.40 high, slowing near platform) worked.
Feeling: confidence 5/5, very happy and a bit surprised it worked on the first flight. Should have paced myself on the 43 lines though.
Next: nothing left, done.
BLOCK DONE