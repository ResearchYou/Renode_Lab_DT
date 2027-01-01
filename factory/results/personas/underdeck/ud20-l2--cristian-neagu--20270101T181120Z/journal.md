# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read problem.md and starter health.c. Wrote the whole health module in one go: new-sample from BARO_SEQ, stuck at 5 equal values, missing after 0.50 s, variance window jump detector on baro_alt - z_est, fault latch, failsafe descent (-0.40, -0.25 below 0.6 m), touchdown/disarm.
Ran `check`: all 16 sample tests PASS.
Feeling: confidence 3/5, frustration 1/5. Fast green on the native suite, but I have no idea if the jump window catches a 1.5 m step before fusion pulls z_est along, and I haven't tested jump at all.
Next: run the twin and look at the first red check.

## Block 1, run 1 (~min 31)
Result: twin passed everything, 30/30, 16/16 checks, all three flights. Jump detected in 0.180 s, stuck in 0.083 s, missing in 0.500 s, landings ~48 s.
Feeling: confidence 5/5, frustration 1/5. First shot green, nice. The only annoying bit was typing 78 lines in one block pushed this block to 31 minutes of session time, so the pace model charged me overtime for one big write.
Next: done, collect points and pizza.

BLOCK DONE