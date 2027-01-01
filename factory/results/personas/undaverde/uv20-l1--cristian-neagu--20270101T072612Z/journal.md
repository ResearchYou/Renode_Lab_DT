# Journal of Cristian Neagu

## Block 1 (~min 0-24)
Doing: skimmed problem.md once, filled in clearance_ms, seq_step, seq_aspects, plan.c (source: problem.md sections 3 and 5, header comments). clearance = ceil(width_mm/12) in bench ms.
Expect: sample check passes.
Result: tests: 8 cases, 0 failed.
Feeling: confidence 4/5, frustration 1/5. Pure stuff is easy, the control loop is the real work.
Next: write uv_control with the startup flash, fixed cycle and debounced button/pedestrian phase.
BLOCK DONE

## Block 2 (~min 24-64)
Doing: wrote uv_control with 1500ms yellow flash, 500ms all red, fixed plan cycle, debounced button (30ms) and pedestrian walk/clear/red sequence. First run refused: 101 typed lines, 1 over hard allowance. Merged two declarations to get under 100.
Expect: most checks green, maybe pedestrian timing tricky.
Result: PASS 18/18, all 11 checks, first actual twin run. Walk started at 0.281 cycles, cycle off 2ms.
Feeling: confidence 5/5, frustration 1/5. Leaderboard points secured before 3 a.m., pizza time.
Next: none, done.
BLOCK DONE

