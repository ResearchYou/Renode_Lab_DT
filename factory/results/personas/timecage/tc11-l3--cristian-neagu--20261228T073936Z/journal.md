# Journal of Cristian Neagu

## Block 1 (~min 0)
Sat down, looked at the starter and the problem. Starter is a level 2 scheduler (one thread per job, DM priorities, budgets counted with cage_step). Level 3 says an overrun can be a step that never returns, so a job can't count its way out. Max 4 jobs, budgets whole ticks. No idea yet how to cut a spinning thread — running the starter once to see the report and how long the loop takes.
Feeling: confidence 3/5, rush 4/5 (2 a.m., want points).
Next: run-twin on untouched starter.

Result: starter fails everything after the first stuck job at 0.722 s. stuck-cut says cut at most 3 ticks after budget, not more than one before; budget-cut says overrun cut from budget to one tick later. Hint from problem: stats read and thread create must be from a thread, not ISR.

## Block 1, run 2 (~min 25)
Doing: added a high-priority monitor thread (prio 0) that wakes every tick, reads each active job thread's runtime stats with k_thread_runtime_stats_get, and when CPU used reaches budget_ticks aborts the thread, joins, reports overrun, and spawns a new thread starting at n+1. Job clears active flag under lock so normal overruns aren't double-reported.
Expect: stuck job gets cut and later releases run on grid; maybe timing/compile issues.
Feeling: confidence 3/5, hacking at 2 a.m., not 100% sure about Zephyr abort/join/stack reuse.
Next: run-twin.

## Block 1, run 2 result (~min 29)
Result: all 16 checks pass, 38/38, done on the second run. Monitor thread worked first try; no double reports, stuck cut in band. Loop is fast enough (~15 s wall per run). Honestly was mostly lucky with the runtime stats API names.

BLOCK DONE