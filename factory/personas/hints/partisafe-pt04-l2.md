# PartiSafe level 2: hints, from orientation to the last detail

## Hint 1: where to start
The starter is the level 1 solution. `host-tests` is red and nothing is simulated: write `ps_after_fault` and `ps_release` first (R9). Then the first job that never returns ends all service, because the supervisor waits for the plugin for ever: `deadline`, `once`, `heartbeat` and most run checks are red while `run-completes` stays green. Begin the supervisor with the deadline (R10).

## Hint 2: the deadline is too long
`deadline` and `backoff` are red, with `held`, while `honest`, `unprivileged`, `report`, `range`, `copy`, `object`, `quarantine`, `once` and `heartbeat` stay green. A plugin run that has not finished is stopped 50 to 100 ms after it starts and answered `TIMEOUT`, and the next job waits the back-off (R10, R14). 200 ms is outside the range.

## Hint 3: a wrong number right after a crash
Only `honest` is red: the first honest job after a fault or a timeout is answered `OK` with a number close to the curve but not on it. The report names the run before it. Read `ps_plugin_run` from start to end: what does version 2 keep in the scratch memory, when does it bring that up to date, and what is left when it dies in between (R1)?

## Hint 4: still wrong after a timeout
Only `honest` is still red, now behind a `TIMEOUT` or an object fault. However the plugin was stopped, its table may be half new. Clear the scratch memory from byte 128 on, or all of it, after every stop and before the next orders go in: the plugin then builds its table again (R1). Clearing before every run costs 8 ms and is accepted too.

## Hint 5: the result is not checked
Only `range` and `held` are red: a result outside 0..1000 is answered `OK` and reaches the valve. Before an `OK`, check the copied result is in 0..1000 and answer `REJECT` otherwise, leaving the last good command on the valve (R11). A rejection is not a fault. Everything else stays green.

## Hint 6: the result is read from shared memory
`copy`, `held` and `range` are red while `honest`, `unprivileged`, `report`, `deadline`, `object`, `quarantine` and the rest stay green. The plugin may write its words again after it signals, and the control loop reads the shared box, so a changed result reaches the valve. Check a local copy and have `ps_command` return only that checked value (R12).

## Hint 7: every kernel object is granted
`object`, `backoff` and `held` are red while `honest`, `unprivileged`, `wall-write`, `wall-read`, `report`, `deadline`, `range`, `copy`, `quarantine`, `once` and `heartbeat` stay green. A semaphore the plugin was never granted must fault with reason 3 and be answered `FAULT` kind `OBJECT` with address 0 (R13). Granting all objects lets the give succeed.

## Hint 8: there is no quarantine
Only `quarantine` is red: three faults close together do not stop the plugin. Three faults within 1000 ms, first to third, put it in quarantine: answer `QUAR` and do not run it until a release job, which is answered `OK` and forgets the faults (R15). A timeout counts as a fault, a rejection does not. Everything else stays green.

## Hint 9: a job is answered twice
Only `once` is red: a faulting job gets two `ANS` lines, one from the handler and one from the loop. Every job is answered exactly once, including a release job, which gets one `OK` (R16). Let `ps_supervisor` do the answering and have `ps_on_fault` only record what happened. Everything else stays green.

## Hint 10: the heartbeat is late
Only `heartbeat` is red, with every other run check green: the heartbeat gap passes 15 ms because a handler waits. `ps_on_fault` runs in the fatal handler and must not wait: no sleep and no semaphore take. The control loop asks `ps_command` every 10 ms and `ps_on_fault` must return at once (R8).
