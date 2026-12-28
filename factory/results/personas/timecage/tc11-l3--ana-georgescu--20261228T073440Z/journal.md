# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md, renode README, include headers, starter sched.c, cage.c, main.c, pure
functions and host tests.
Starter is a level-2 DMS scheduler: one Zephyr thread per job, thread counts budget_steps and
reports an overrun when it runs out of steps. At level 3 the overrun is a cage_step() that
spins forever inside the thread: counting steps cannot cut it.

Design: a high-priority monitor thread wakes every tick, reads the job thread's run-time
statistics (thread context, not ISR: kernel forbids stats reads and thread creation in ISR)
with k_thread_runtime_stats_get(), compares CPU time since release start to the budget in
microseconds. At >= budget it aborts the job thread (k_thread_abort from a thread), reports
one overrun/window push, and recreates the job thread at release n+1 so the next grid
release runs exactly once. Sleeping steps don't count as CPU time in thread stats, which
matters for the status job's bus sleeps. Priority: monitor K_PRIO_PREEMPT(0) above jobs.

Realism note for mentors: reading per-thread runtime stats from a thread and aborting a
runaway thread is realistic on Zephyr; abort mid-step means the driver must tolerate an
unfinished peripheral transaction (here cage_step's token stays stale, but cage_begin
refetches the token next release, so OK). On the twin, the spin never hits the bus so abort
is clean.
Next: edit src/sched.c.

## Block 1, run 1 (~min 5)
Did: rewrote src/sched.c with monitor thread (priority 0), thread runtime stats baseline per
release, abort + recreate at budget. Host tests pass (no pure changes).
Expect: build fine; stuck releases cut near budget+1 tick; check report shows whether stats
get of another thread and abort/recreate work in the twin.
Next: run-twin.

## Block 1, run 1 result (~min 7)
Result: all 16/16 checks, 38/38 points on both drawn seeds, first run. Runs took ~16-17 s CPU
each (budget 80 s, ref worst 24.5 s, so the 1-tick monitor polling is affordable).
Feeling: confidence 5/5, satisfaction high. The level-3 twist is clean: thread runtime stats
+ k_thread_abort from a monitor thread, recreate at n+1.

Mentor notes:
- The trap the brief telegraphs is doing the stats read or k_thread_create in a timer ISR;
  the kernel prints a clear message, good teaching point, though the sentence "read them from
  a thread" basically gives the design away.
- Polling every tick is simpler and well inside the 3-tick band; a tighter design would arm
  a one-shot timeout to the remaining budget, but with tick-grain budgets the poll is fine
  and costs ~17 s CPU in Renode over 20 virtual seconds.
- Realism: aborting a thread stuck inside a step is realistic in Zephyr; in real hardware a
  stuck driver loop would need the token/peripheral state re-initialised after abort. Here
  cage_begin refetches the token, so the model is kinder than real hardware.
- Counting budget_steps in the caller is now dead weight for the stuck path but harmless,
  and still covers the non-stuck overrun path if any draw has a release that returns
  CAGE_MORE past its step count.
BLOCK DONE