# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter: ps_pure.c and supervisor.c have the level-2 TODOs. The pure-function helpers (size, legal, layout, classify) already look right; I rewrote ps_after_fault to keep the last three fault times and return 80 ms or PS_QUARANTINE, and ps_release to clear the count. In supervisor.c I added a 70 ms semaphore deadline: on timeout abort and answer TIMEOUT, on fault answer FAULT, count both toward the health history for quarantine, release job answers OK and clears quarantine, quarantined jobs answer QUAR, out-of-range results rejected without touching the held command. Host-side sample checks came from the statement (source: problem.md "The pure functions").
Expect: host tests green, then a twin run showing faults/timeouts/quarantine handled; heartbeat and held should survive because the control loop runs at highest priority.
Feeling: confidence 4/5, frustration 1/5. The Zephyr APIs are new to me (source: ps.h and supervisor.c starter) but the code shape is familiar.
Next: run `check` to compile and run the host tests.

## Block 1, run 1 (~min 3)
Doing: ran `check`: 37/37 host cases pass (pure functions good).
Expect: twin run tests the full supervisor; hopefully most checks pass, maybe a race or API detail.
Result: 39/39, all 18 checks pass on the first run. The 70 ms deadline, 80 ms backoff, quarantine after three faults and held-command logic all work.
Feeling: confidence 5/5, frustration 1/5. Honestly Zephyr userspace was not as bad as expected; the starter already gave the mem-domain and semaphore plumbing, the rest is just state logic.
Next: done, write feedback.

BLOCK DONE