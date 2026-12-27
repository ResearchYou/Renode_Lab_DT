# TimeCage level 1: hints, gentle to specific

Each hint names the check it helps with.

1. (all checks) Read the text of the first failing check: it names a job, a release, what was
   measured and the limit, with a time. Find that time in `oven.log`.
2. (`host-tests`) Write the pure functions first and run `bash tests/run.sh` until every worked
   example passes. Nothing else needs the simulation.
3. (`analysis`) Work one worked example of the response times on paper. The sum for a job has its
   own cost once and the cost of every higher priority job as often as that job can be released
   while this one is being served. A partly used period counts as a whole release.
4. (`analysis`) Iterate from the job's own cost until the value stops changing. One round is not
   enough, and a value past the deadline ends the iteration.
5. (`analysis`) The bench shows a new table only after you report `ok = false`. Read, analyse and
   report in a loop until a table is accepted; only then write `START`.
6. (`release-once`) Release `n` is due at a tick you can compute from `t0`, the period and `n`. Do not
   keep a time you add to, and do not sleep "for one period".
7. (`release-latency`) A relative sleep starts when you call it, so it adds the time your work took,
   and rounds up to the next tick. The kernel can sleep until an absolute tick.
8. (`deadline`, `priority`) One thread for each job lets the kernel pre-empt. Decide what each
   thread's priority is from the table that was accepted, not from the job number.
9. (`priority`) In Zephyr a smaller number is a higher priority, and a thread that has not yet been
   released must not stop a lower one from running.
10. (`release-once`, `run-completes`) Stop asking for steps when `cage_step` says `CAGE_DONE`, and give
    the processor back: a job or a report in a loop floods the bench.
