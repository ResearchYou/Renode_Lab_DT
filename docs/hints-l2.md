# TimeCage level 2: hints, gentle to specific

Each hint names the check it helps with.

1. (all checks) Read the failing check's text first. `CMD`, `OVR`, `MISS` and `BLOCK` in `oven.log`
   show what the bench and you did at that time.
2. (`host-tests`) `sched_release_owed` and `sched_window_push` are the whole of the table change's
   arithmetic. Get their worked examples right before you touch the scheduler.
3. (`budget-cut`) Your job asks for the steps one at a time. How many has it had for this release?
   A release that uses exactly its budget is not an overrun.
4. (`overrun-report`) Report when you give the release up, with the index of the release you gave up,
   and only then.
5. (`mode-change`) The `k`-th overrun in the window changes the table. Old overruns leave the window:
   keep their times, not a count.
6. (`mode-change`, `mode-return`) A table change does not move any grid and aborts nothing. Ask, for
   each release before it starts, whether it is owed under the table that is active at its due time.
7. (`mode-change`) The command comes in an interrupt and the overruns from the job threads. Both
   change the same state: protect it, and remember when the change happened.
8. (`mode-return`) Command 0 also clears the overrun count.
9. (`miss-report`) After a release completes, compare the time with its due time and its deadline. A
   cut release is not a missed one.
10. (`release-once`, `release-latency`) A job that was held up finds its next release already due:
    it starts at once. An absolute sleep to a tick that has passed still waits.
11. (`critical-deadline`) If the critical job misses, an overrun was not cut in time: look at
    `budget-cut` first.
