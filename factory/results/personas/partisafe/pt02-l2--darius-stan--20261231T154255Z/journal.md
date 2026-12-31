# Journal — Darius Stan

## Block 1 (~min 0-20)
Read the problem mostly skipped to the examples and the "Where to start" list. Saw the two TODO comments in `src/ps_pure.c` and `src/supervisor.c`. First did the pure functions for quarantine/backoff: kept the last two fault times in `at_ms`, if the oldest of the two + this one is within 1000 ms return `PS_QUARANTINE`, otherwise shift and return 80 ms. `ps_release` sets `n = 0` (source: problem.md "The pure functions", examples E6, tests in test_pure.c).
Expect: host tests green.
Result: `check` gave 37/37 ok, exit 0.
Feeling: confidence 3/5, frustration 1/5. Python brain handles the list/window logic fine, C structs are weird but the starter code mostly showed the pattern. Supervisor still looks scary with threads/semaphores.
Next: read the TODO in supervisor.c and try the deadline/release/quarantine/reject stuff.

BLOCK DONE

## Block 2 (~min 20-40)
Doing: rewrote the supervisor loop: release job clears health/quarantine and answers OK; quarantined jobs answer QUAR; take on `done` with a 70 ms deadline; if faulted or timed out, call `ps_after_fault`, answer FAULT or TIMEOUT, sleep the back-off or set quarantined on PS_QUARANTINE; reject cmd outside 0..1000.
Expect: host tests still green, run completes, deadline/range/quarantine/object/copy checks maybe green.
Result: run finished after a long wait (twin was busy 11 min, not counted): 39/39 points, 18/18 checks pass, verdict pass! Even `deadline`, `copy`, `object`, `quarantine`, `once`, `heartbeat` all green.
Feeling: confidence 5/5, frustration 0/5. Nice, first twin submit and everything passed. C structs were less scary than expected because most of it was already in the starter.
Next: session solved.

BLOCK DONE