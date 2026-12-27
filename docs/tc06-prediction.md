# tc06: prediction, written before the first pod (sources read, no run made)

Q1. Not (a), not (c), not (d). Candidate (b), in a sharper form: on ARM (no `CONFIG_USE_SWITCH`) `z_arm_pendsv`
calls `z_thread_mark_switched_out` (which zeroes `usage0`) and `z_thread_mark_switched_in` (which sets it) around
the change of `_current`, with SysTick able to pre-empt PendSV. `z_sched_thread_usage` of the current thread
computes `now - usage0` without testing `usage0 != 0`. A tick handler in either window therefore adds the whole
cycle counter since boot (at 3.43 s about 576e6 cycles) to the thread, not one tick. "At least 500 us" is true
because it is about 3 400 000 us.

- Seed 14, job 2 release 17: charged at the cut above 1e8 cycles (limit about 2.5e6).
- Releases of the 23 level 3 runs that carry it: 1 (that one). All other releases: charged - ran within
  +- 250 us (none above 250 us).
- The cycle counter between two tick handlers advances by one tick (84 000 cycles) within handler latency; no
  interval is off by a whole tick.
- Levels 1 and 2: not touched (they never read the statistics).
- Remedy (i), timing functions (DWT as the clock): does not cure it, the accounting is the same; either the
  same huge charge or, if this Renode has no counting DWT on the board, statistics that stay at 0.

Q3 after a remedy that removes the window: B past min/median/max 4/17/18 steps, short 0; C + a tick -1/8/16,
short 1; C2 -3/8/9, short 3; behaving releases cut: 0 for all three.
