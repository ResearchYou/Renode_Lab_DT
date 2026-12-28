# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, cage.h, sched.h, sched.c, sched_pure.c, prj.conf.
Terms I had to look up/guess: "band", "tick" (given 500 us), "stuck release".
Problem says an overrun is a step that never returns; must cut it at the budget
and at most 3 ticks after. prj.conf has CONFIG_THREAD_RUNTIME_STATS=y, and
problem warns not to read thread runtime statistics or create a thread in an
interrupt handler -> probably a high-priority monitor thread that sleeps and
reads stats, aborts the stuck thread, reports overrun, and recreates it.
The level 2 structure is already given; pure functions pass their examples by
reading them. Next: add the monitor thread to sched.c.

## Block 1, run 1 (~min 12)
Doing: added a highest-priority keeper thread. It wakes every tick, reads each
busy job's execution_cycles via k_thread_runtime_stats_get (from a thread, not
an ISR -> source: problem.md "The lab's kernel" warning + prj.conf), and if a
job used more than its budget + 1 tick it aborts the job thread, calls
overrun(j,n) and recreates the thread starting at n+1 (create from keeper
thread, not ISR). Threshold budget+1 tick chosen so a job using <=budget-1 tick
is never cut and cut stays inside budget..budget+3 ticks.
Expect: build OK; stuck-cut maybe passes; possibly timing/conversion bugs.
Feeling: confidence 2/5, frustration 2/5, many undefined terms but idea clear.

## Block 1, run 1 result (~min 37)
Result: all 16 checks PASS (38/38), both seeds, run reaches END in 20.01 s.
The keeper idea worked first try. I was surprised the cycle-to-nanosecond
conversion and the budget+1 tick threshold passed "cut at its budget" and
"cut in its band" without adjustment.
Feeling: confidence 5/5, frustration 1/5. Relieved; the wording was dense but
the warning about reading stats from a thread pointed straight at the design.
Next: none, task passed.
BLOCK DONE

