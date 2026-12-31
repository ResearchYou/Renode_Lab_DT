# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom, then ps_pure.c and supervisor.c. The pure functions are mostly done; the TODOs are in ps_after_fault and ps_release. Also read the sample test to see corners: three faults within 1000 ms (1000 included) quarantine; 0,900,1800 then 1900 quarantines.
Doing: changed RESTART_MS to 100 (source: problem.md R14, 40..200 ms), and kept the last three fault times in h->at_ms. ps_release sets h->n=0.
Expect: host-tests go green, other checks still red because supervisor TODOs remain.
Result: check says 37 cases, 37 passed, 0 failed. host-tests are green.
Feeling: confidence 3/5, frustration 1/5. The pure part was clear once I read the test cases; supervisor still has all the scary TODOs.
Next: implement the supervisor deadline, range check, quarantine, and release job.

## Block 2, run 1 (~min 20)
Doing: in supervisor.c added own.quarantined. Release job resets health/quarantine and answers OK with the held command without running the plugin (source: problem.md "release"). If quarantined, answer QUAR without running. Otherwise wait on done with K_MSEC(70) deadline (source: problem.md R10), abort plugin, check fault/timeout/range before applying the command. Timeouts and faults call ps_after_fault and quarantine when it returns PS_QUARANTINE; rejections answer REJECT and do not count (source: R11/R15).
Expect: build, host-tests, deadline, range, copy, object, quarantine, once, backoff all green.
Feeling: confidence 3/5, frustration 2/5, I am afraid I missed a race or the exact deadline timing.
Result: run-twin passed everything! 39/39 points, 18/18 checks, LAB_RESULT verdict=pass. I am honestly surprised it worked the first time. The report shows honest, report, deadline, range, copy, object, quarantine, once, heartbeat all green.
Feeling after: confidence 5/5, frustration 1/5. Very relieved.
Next: session is done since the task passed. Write feedback.
BLOCK DONE

