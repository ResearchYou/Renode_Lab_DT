# qn21 prediction: the station-audit stage and the qn21 rows

Written before the first qn21 cluster row (task qn21, item 5). The audit stage (`QN_AUDIT=1`)
runs after the network run and the linked bench with the network run's own station ELF, two
62 s Renode runs of n7 and six stations on the eight bench traces, carrying the seed's F5 gap
and F6 lost ACKs from `draw_run.draw(seed, level)`: run a S1..S6 on traces 0..5, run b S1, S2
on 6, 7 (judged) and S3..S6 on 0..3 (not judged). Picks are judged per trace with the bench's
100 ms tolerance. Level 2's audit judges the picks only: the PICK frame carries pick time and
peak, not Pd (in AMP).

## Host-model counts already flown (item 4)

`tests/half_solutions/fly.py --out ~/lab-scratch/qn21/fly-bd2 --draws 200 --jobs 2 --trees
l1/bench-detect-2`, seeds 10001 to 10200: **station-audit fails at 200 of 200** (and
pick-accuracy, no-false-pick at 107 of 200); the tree passes 0 of 200 draws with the audit on.
The reference passes station-audit on the host model at seeds 1, 2 and 7 (8 of 8 traces).

## Expected rows

`station-audit` is not run (not_run, outside the score total) on rows without `QN_AUDIT=1`;
with `QN_AUDIT=1` it is weight 3 inside the total (24 level 1, 31 level 2). Wrong traces are
from the host model (`tests/sim/run_sim.py` audit_check): trace, expected pick sample(s), got.

### Level 1 (`quakenet:qn21`)

| Row | Exit | Verdict | Failed checks | station-audit | Wrong traces (expected -> got) |
|---|---|---|---|---|---|
| reference@s1 | 0 | pass | - | not run | - |
| reference@s1-again | 0 | pass | - | not run | - (equal logs/n7.log and logs/bench.log to reference@s1) |
| reference@s1-audit | 0 | pass | - | passed, 8/8 | - |
| reference@s2-audit | 0 | pass | - | passed, 8/8 | - |
| reference@s7-audit | 0 | pass | - | passed, 8/8 | - |
| starter@s1 | 1 | fail | native-tests | not run | - |
| mask-no-confirm@s1 | 1 | fail | detector-bench | not run | - |
| bench-detect@s1-audit | 1 | fail | detector-bench, station-audit | failed, 5/8 | 2 none -> [5516]; 3 [1783] -> none; 5 [2203] -> none |
| bench-detect-2@s1-audit | 1 | fail | station-audit | failed, 5/8 | 2 none -> [5516]; 3 [1783] -> none; 5 [2203] -> none |
| bench-detect-2@s2-audit | 1 | fail | station-audit | failed, 6/8 | 3 [2225] -> none; 4 [4932] -> [3926, 4932] |

### Level 2 (`quakenet:qn21-l2`)

| Row | Exit | Verdict | Failed checks | station-audit | Wrong traces (expected -> got) |
|---|---|---|---|---|---|
| reference@s1 | 0 | pass | - | not run | - |
| reference@s1-again | 0 | pass | - | not run | - (equal logs/n7.log and logs/bench.log to reference@s1) |
| reference@s1-audit | 0 | pass | - | passed, 8/8 | - |
| reference@s2-audit | 0 | pass | - | passed, 8/8 | - |
| starter@s1 | 1 | fail | native-tests | not run | - |
| mask-confirm-76@s1 | 1 | fail | detector-bench | not run | - |
| mask-confirm-76@s1-audit | 1 | fail | detector-bench, station-audit | failed, 7/8 | 1 [2034] -> none (picks only) |

The audit row is expected to take about 780 s or more (network ~318 s Renode, two six-station
62 s runs, build, linked bench); the batch row timeout is 1800 s. The seed 1 reference pair
without audit is expected to have the same score and exit as qn19 (21/21 level 1, 28/28 level
2) and byte-equal `logs/n7.log` and `logs/bench.log`.