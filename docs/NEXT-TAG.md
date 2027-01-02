# For the next image (ps24)

- **labkit 1.17.0**: slices with pace marks, the budget's sentence, a reset macro, rows `loop_late` and `reset_loop_late` in segment P,
  `results.not_shown` (many checks say "the stop is not shown": today such a check fails, which is right; it should say so in one place),
  `results.build_errors`. Until then a run stopped at its budget in the second half of a segment is void: "run it again".
- **Budgets from data**: `results.json` carries no processor time of a segment. Write it down first, then three times the dearest accepted run.
- **V1 by the clock** (rule 10e of the contract): `redteam_timeline` passes every check of the run when the valve sticks in the first of two strokes
  (seed 14); only the host suite stops it. Draw V1 over more strokes, or name the host case as the rule asks.
- **1500 MiB a pod**: level 1's dearest row used 1228 of 1240.
- A matrix costs 83 pod hours because every row runs three segments. Most wrong programs fail in one: a switch that flies the segments of a
  row's own checks (and all three for the reference, the red team and the accepted programs) would save more than half.
