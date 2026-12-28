# Journal of Ioana Popescu

## Block 1 (~min 0-20)
Read problem.md from top to bottom, then looked at the three empty files and main.c. Level 1 modules are already done; I only write planner.c, record.c and fault.c.
Doing: wrote record.c. Used crc32 over first 12 bytes to check both copies, pick newer valid generation, write same new record to A and B.
Feeling: confidence 3/5, nervous about planner energy numbers.

## Block 2 (~min 29-59)
Doing: put fault.c and planner.c back compactly. Ran host suite: planner-on-at-140-with-20-s-to-eclipse failed (I had forecast payload drain, but expected on), and record repair test expected generation 3 not 1. I changed planner forecast to charging rate without payload (net = array - 16) and kept a small hysteresis, and I kept the generation counter across a failed record_load instead of resetting it.
Result: run 3 passed everything: 103/103 host tests, all 16 bench checks, 34/34 points. Energy floor 57.1% vs 44%, payload yield 66.8% vs 30%.
Feeling: confidence 5/5, relieved. The record repair test surprised me but makes sense now: a store after both copies are invalid still counts up.
Next: write feedback.json when the session ends.
BLOCK DONE