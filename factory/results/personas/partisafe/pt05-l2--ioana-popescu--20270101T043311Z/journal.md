# Journal of Ioana Popescu

## Block 1 (~min 15)
Read the whole problem once, then the starter files. The "Where to start" list says start with `ps_after_fault` and `ps_release` in `src/ps_pure.c` (source: problem.md "Where to start"). I kept the last three fault times in `h->at_ms`, shifting the old ones out, and quarantine when the third fault is at most 1000 ms after the oldest (1000 included). Otherwise I return 80 ms as the back-off, which is between 40 and 200. `ps_release` just sets `h->n = 0`.
Expect: host-tests green so the twin run can proceed past that check.
Result: 37 cases, 37 passed. Host-tests green.
Next: step 2 of "Where to start", stop a plugin that does not finish (deadline 70 ms, inside 50..100) and answer TIMEOUT, then sleep the 80 ms back-off. If `ps_after_fault` says quarantine, I just mark `own.quarantined` for now.

## Block 1, run 1 (~min 23)
Doing: added `DEADLINE_MS 70`, a `quarantined` flag, and `k_sem_take(&done, K_MSEC(DEADLINE_MS))`; on timeout abort, answer TIMEOUT and rest.
Expect: deadline and backoff green, maybe range/copy still red.
Feeling: confidence 3/5, a bit rushed that the typing count went over 25 already.
Result: 27/39, 13/18 checks. deadline, backoff, copy, object, heartbeat, unprivileged, report, wall-write, wall-read, once pass. Red: honest (job 4: answered 883, curve 907, after a FAULT), held (valve got -5), backoff (job 43 ran 4847 us after fault 42), range (job 19 not rejected), quarantine (job 37 got OK), and R1. I look at job 3 and 4 in the log: job 3 faulted, then job 4's curve is wrong. Reading plugin.c again, the curve table at scratch+128 is reused between runs (`table->ready` stays magic), so the plugin uses the previous job's `c1`. Also the valve -5 is the RANGE result being accepted because I have not added the 0..1000 check yet.
Next: clear the scratch before each job so the plugin rebuilds its table, reject results outside 0..1000, implement quarantine (QUAR answers and release job forgets faults). Then rerun.
Feeling after run: confidence 2/5, frustration 3/5. "Nu inteleg" why table reuse was not obvious from the statement, but the plugin source shows it. Also my block is over 20 min.
BLOCK DONE

## Block 2, run 2 (~min 43)
Doing: (1) handle the release flag first: `ps_release`, clear `quarantined`, answer `OK` with the held command, no plugin run; (2) if quarantined and not release, answer `QUAR` without running; (3) zero all of `ps_scratch` before each job so the plugin's table is rebuilt for the current orders; (4) reject any result outside 0..1000 with `REJECT`, leaving the held command alone.
Expect: all five red checks should go green, maybe a new timing issue from the 8 ms table rebuild but statement says it still fits R1.
Feeling: confidence 3/5, hopeful.
Result: 39/39 points, 18/18 checks, verdict pass! Since run 1: 5 fixed, 0 broken, 0 still failing. Honest, held, backoff, range, quarantine all green. The stale table was indeed the problem, and zeroing the scratch before each job fixed the curve and R1. Rejecting out-of-range fixed held/range. Quarantine and release fixed R15 and the backoff on job 43.
Feeling: confidence 5/5, relieved. All 18 checks green in run 2, well inside the two hours.
Next: session is passed; write feedback when the harness asks.
BLOCK DONE

