# Journal of Sofia Martins

## Block 1, no run yet (~min 0-24)
Read problem.md, include/sched.h, include/cage.h, tests and run.sh.
Equations written down:
- DM order: sort jobs by deadline_ticks ascending (source: problem.md "Deadline-monotonic priorities").
- Response time fixed point: R_i = C_i + sum_{j higher} ceil(R_i / T_j) * C_j, C = budget * step_us, T in microseconds (source: problem.md "Response time"). Stop when R unchanged or R > D (then SCHED_MISSES).
- release tick: t0 + n * period. Next index strictly after now: floor((now - t0)/period) + 1 if now >= t0, else 0.
Abbreviations I checked: tick = 500 us (source: problem.md "The bench and your firmware"); DM = deadline-monotonic. "SPEC section 7" is mentioned in cage.h but that SPEC file is not in the workspace. "step_us" field is in cage.h and used as the step duration.
I implemented sched_dm_order, sched_response_times, sched_release_tick and sched_next_index in src/sched_pure.c using uint64_t inside the fixed point so the ceil multiplication does not overflow. Used simple selection sort, not pointers/bitmasks.
Result: ran `check`: all 7 worked examples PASS (logs/check-01.log).
Feeling: confidence 3/5, satisfaction 4/5. The maths part is clear; the scheduler part with sleeps and pre-emption is the part I need to think about next.
Next: design sched_run around ticks: wait for accepted table, report analysis with period/deadline * 500 us and cost budget * step_us, then use DM priorities between steps.
Typing: 36 lines this block, costs 24 min.
BLOCK DONE

## Block 2, before run 1 (~min 24)
Doing: wrote sched.c. `analyse()` converts period_ticks and deadline_ticks to microseconds by *500 (CAGE_TICK_US) and budget_steps to microseconds by *step_us (source: problem.md "For each job the table holds..."), calls sched_dm_order and sched_response_times, reports with cage_analysis. Loop polls cage_table_next, sleeping 1 ms when no new table, until ok=true.
Then cage_start() gives t0. Main loop uses ticks: announce each job's release when now >= t0 + n*period (source: problem.md "The grid"), call cage_begin before any cookie? no, before any steps. Among running releases pick the one that comes first in DM order, do one cage_step and loop again so a newly due higher-priority release pre-empts between steps. If nothing running, sleep absolutely to the earliest next release tick.
Expect: bad tables refused with SCHED_MISSES on the miss job, good table accepted, START, then all releases run. Possible trouble: I am not sure cage_table_next sees a new table immediately after a refusal, and not sure the Zephyr sleep macro K_TIMEOUT_ABS_TICKS with k_uptime_ticks is exact. Let's see.

## Block 2, after run 1 (~min 32)
Result of run-twin: all 9 checks PASS, 18/18 points, both seeds, level-1 pass. Analysis, release-once, release grid, deadlines, deadline-monotonic pre-emption and run completion all green (logs/run-01.log). My worries about the table polling sleep and the absolute sleep did not cause a failure.
Feeling: confidence 5/5, relief 5/5. The equations matched the bench's measured response times; the only trick was checking the clock before every single cage_step so a shorter-deadline release takes over between steps.
Next: done with level 1; if asked for feedback I will write it.
BLOCK DONE

