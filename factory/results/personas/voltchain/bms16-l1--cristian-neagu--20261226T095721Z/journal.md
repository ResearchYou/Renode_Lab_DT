# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed the problem and the starter. chain.c and bms.c already look filled in; the only empty stubs are soc_update, limits_update and protect_update in proto.c. Copying the exact rules from problem.md: coulomb count with aged cell 6 at half capacity, OCV reset after 2 s rest, limits from min/max cell and hottest module with charge latch, protection flags and one-shot opening at <=50 A. Supposed to be the fast path, will run the twin right after.
Expect: host tests mostly green, maybe some edge semantics off.

## Block 1, run 1 (~min 20)
Result: run-twin passed everything on the first shot, 34/34, 18/18 checks, passed=1. F6 precharge retry, F4 comms loss, F5/F8/F9 bad/stale records, F7 contactor under load, taper, thermal, SoC and balancing all green. Had to compact the proto.c code to stay at the 50-line typing pace because my first version was 117 lines.
Feeling: confidence 5/5, very happy, the loop was fast once the twin actually ran.
Next: write feedback and grab the leaderboard points.
BLOCK DONE