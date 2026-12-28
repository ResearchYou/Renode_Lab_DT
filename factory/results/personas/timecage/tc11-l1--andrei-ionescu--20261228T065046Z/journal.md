# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 0, charged ~40 due to 139 lines > pace)
Started from the starter code, skimmed the headers first, then problem.md. I know DM and worst-case response-time analysis from STM32/RTOS work, so the pure functions were straightforward: sort by deadline, fixed-point R = C + sum ceil(R/T)*C, stop at deadline. For sched_run I kept it single-threaded: poll due releases from t0 on the grid, always take the highest-priority (shortest relative deadline) due or active job, sleep to the next grid tick only when nothing is due. That avoids lower-priority steps while a higher-priority release is pending, and checking after every step means preemption happens at the next 500 us tick. Wrote the whole thing before compiling (fixed a typo I spotted). Host check passed all 7 examples on first try.
Source: problem.md "What to build" and "Pure functions" for the formulas and examples; Zephyr k_sleep absolute tick from cage.c's cage_start comment.
Feeling: confidence 4/5, annoyance 2/5 (Zephyr/renode is unfamiliar, and why does the first helper in cage_start use that abs-tick trick).
Next: run the twin and see the bench report.

## Block 1, after run 1 (~min 40)
Did: ran the twin; it passed 9/9 checks, score 18/18, both drawn seeds. Build, pure functions (48/48), analysis, release-once, release grid, deadlines, preemption and end-of-run all green.
Result: passed on the first run. No hints used, 11 runs left.
Feeling: confidence 5/5, satisfaction high; slight annoyance that the block charged 39.7 min for 139 typed lines, but I wrote the whole solution up front like I normally do and it worked.
Next: none, task complete. If the harness wants feedback.json, write it as Andrei: direct, compares Zephyr to CubeIDE/Keil, praises the automated checks, complains about tick-granularity sleep behavior and the unfamiliar tooling, harsh on tooling usability.

BLOCK DONE