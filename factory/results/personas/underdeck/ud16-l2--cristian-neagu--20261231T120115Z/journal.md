# Journal of Cristian Neagu

## Block 1, start (min 0)
Scanned problem.md and health.c skeleton, plus the sample tests. Task is only health.c: stuck/missing baro detection, failsafe descent, touchdown. Wrote it straight away: count repeats on new BARO_SEQ samples (fault at 4 repeats), timeout 0.5 s since last sample (accumulate dt), latch fault, new_fault only on detection step, descent -0.35 above 1 m and -0.25 below (real speed overshoots ~0.1), touchdown when in failsafe and z<=-0.015, disarm with touchdown. Guessed speeds by the "just arrives" hint in the problem; not fully sure about touchdown speed margin.
Expect: native tests pass, then flight checks decide whether descent is fast enough / slow enough at touchdown.
Feeling: confidence 3/5, caffeine 5/5.
Next: run tests/run-twin.

## Block 1, run 1 (min ~3)
Result: 16/16 checks, 30/30 points, both flights passed first try. Stuck fault at 40.766s detected in 0.094s, missing at 0.500s after last sample; landings at 48.963s and 54.201s, touchdown 0.25 m/s. Host suite 48/48.
Feeling: confidence 5/5, very happy, back to pizza. Guessed the two descent speeds right from the "just arrives" clue.
Next: none, done.
BLOCK DONE