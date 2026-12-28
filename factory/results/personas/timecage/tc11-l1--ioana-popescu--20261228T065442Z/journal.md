# Journal of Ioana Popescu

## Block 1 (~min 0-20)
Read problem.md from top to bottom and looked at the starter files and cage.h/sched.h. I was surprised there is no main loop given; I have to write the scheduler myself. The pure functions looked doable from the examples.

Done: implemented sched_dm_order (selection sort by deadline, source: problem.md rule 2), sched_response_times (fixed point iteration with ceil(R/T), source: problem.md rule 3), sched_release_tick and sched_next_index (source: problem.md examples).
Check: all 7 sample tests passed on the first try. That was a relief.
Feeling: confidence 3/5, anxiety 2/5. I understand the pure functions, but the Zephyr scheduler with timing and pre-emption is new to me (source: problem.md "The grid" and the limits table).
Next: write sched_run in src/sched.c: loop over tables with cage_table_next/cage_analysis until ok, then cage_start and run jobs by deadline-monotonic priority.
BLOCK DONE

## Block 2, run 1 (~min 29-68)
Doing: wrote sched_run in src/sched.c. It loops cage_table_next/cage_analysis until ok=true, converts tick deadlines/periods and budgets to us, uses sched_dm_order and sched_response_times (source: problem.md "What to build" 1-3). After cage_start it announces each release when k_uptime_ticks reaches its grid tick, always steps the highest-priority busy job, and sleeps to the next release only when nothing is due (source: problem.md "The grid" and limits table).
Expect: at least analysis passes and the run starts; maybe timing/preemption bugs show up in the report.
Feeling: confidence 2/5, anxiety 4/5. I am not used to writing a scheduler without an RTOS, and I had to rewrite it compactly because of the typing allowance.
Result: all 9 checks passed, 18/18 points, both seeds! Build, host tests, analysis, release-once, grid, deadline, pre-emption, end all green. I honestly expected the timing part to fail.
Feeling: confidence 5/5, relief 5/5. The pure functions were the easy part; the tricky part was understanding the grid and that I must not sleep while a release is due. Reading the limits table carefully paid off.
BLOCK DONE