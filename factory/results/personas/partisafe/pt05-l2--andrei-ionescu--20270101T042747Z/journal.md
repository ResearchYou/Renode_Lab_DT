# Journal of Andrei Ionescu

## Block 1, run 1 (~min 0-8)
Read the starter first, then skimmed problem.md. This is the level 2 upgrade: the wall is
already there (domain with scratch + libc), the supervisor loop is missing four things:
deadline, range reject, quarantine + release, and ps_after_fault/ps_release.
Wrote it all in one go, as usual.
- ps_after_fault: keep the last fault times, quarantine when now minus the earlier of the
  last two faults is <= 1000 ms (source: problem.md "ps_after_fault": 0,900,1800,1900
  quarantines at 1900). Back-off 50 ms (within 40..200).
- ps_release: h->n = 0.
- supervisor: release -> OK + ps_release + clear quarantine, don't run plugin; quarantine ->
  QUAR; k_sem_take with K_MSEC(70) -> TIMEOUT, abort, count as fault; fault -> FAULT and
  count; cmd out of 0..1000 -> REJECT without touching own.command; good -> set command + OK.
  k_thread_abort happens before reading box->cmd, so the toctou late write never happens.
Expect: host-tests should pass, most run checks green, maybe something with held/heartbeat.
Feeling: confidence 3/5 (Zephyr names are new to me), frustration 1/5.
Next: run-twin.

## Block 1, run 1 result (~min 20)
Result: 36/39, only R1 failed: job 4 answered 991, curve is 884, after job 3 FAULTed.
Everything else green on the first run: wall, deadline, backoff, quarantine, copy, object.
Read plugin.c again: v2 caches the curve table in ps_scratch (TABLE_OFF 128); a job that
faults in the middle (wr_valve) leaves half the table with the previous job's c1. Next run
uses the stale half. Scratch is ours between runs, so I clear PS_SCRATCH_LEN bytes before
each job and let the plugin rebuild the table (8 ms, still under deadline).
Expect: R1 green.
Feeling: confidence 4/5, annoyance 2/5 at Zephyr/lab specifics rather than C.
Next: run-twin again.

## Block 1, run 2 result (~min 27)
Result: 39/39, 18/18 checks. R1 green after clearing the scratch between jobs.
All checks passed on the second run. Session done.
Feeling: confidence 5/5, satisfied; still think the Zephyr devicetree/memory-domain
naming is more ceremony than it needs to be.
Next: write feedback.

BLOCK DONE