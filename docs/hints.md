# Level 1

## Hint 1: where to start
Both files are stubs. `host-tests` is red and nothing is simulated. Write the six functions of `src/ps_pure.c` first and check them with `bash firmware/tests/run.sh`. Then write `ps_supervisor`: wait for a job, run the plugin in a thread, answer. While nothing runs, `unprivileged`, `honest`, `wall-write`, `wall-read`, `report`, `held`, `restart` and `heartbeat` are red while `run-completes` stays green.

## Hint 2: the region size is one step short
`host-tests` prints `FAIL size_33: expected 64, got 32` and nothing is simulated. `ps_region_size` must return the smallest power of two that is at least 32 and at least `len` (R9). Rounding down gives the plugin a region smaller than its data: its own honest writes would then fault. A length that is a power of two already stays as it is.

## Hint 3: the plugin runs privileged
`unprivileged`, `wall-write`, `wall-read`, `report`, `held`, `restart` and `heartbeat` are red while `honest` and `run-completes` stay green. A privileged thread reaches all memory and the bench registers, so the wall never stops it (R2). Create the plugin's thread with the user flag so it is an unprivileged user thread with its own stack.

## Hint 4: the domain lacks the libc partition
`honest`, `unprivileged`, `wall-write`, `wall-read`, `report`, `held` and `restart` are red while `heartbeat` and `run-completes` stay green. Every user thread needs `z_libc_partition` in its memory domain, besides its own partitions (R2). Add it to the plugin's domain. Without it the thread faults before its first instruction.

## Hint 5: the answer comes before the result
Only `honest` and `held` are red: jobs are answered with the box before the plugin has finished, so the valve gets the wrong command. Wait for the plugin's signal, read the result once, answer `OK` with it and let `ps_command` return that value (R1, R6). Everything else stays green.

## Hint 6: the fault report has no address
Only `report` is red: a fault is answered with the wrong kind, thread or address, or not in time. Report the fault with the thread, the kind from `ps_classify` and the address from the handler, which is 0 when there is none, within 20 ms plus 5 ms (R5). Do not rebuild the report from the orders.

## Hint 7: too slow to restart
Only `restart` is red: the job offered right behind a fault starts later than 105 ms after the `FAULT` line. The plugin must run again within 100 ms of a fault, both 0 ms and 100 ms accepted (R7). A fixed 500 ms pause is too long. Start the next job from `ps_supervisor` after the fault.

## Hint 8: the neighbour is inside the wall
`wall-write` and `wall-read` are red, with `report`, `held` and `restart`, while `honest`, `unprivileged`, `heartbeat` and `run-completes` stay green. The plugin's domain grants a partition covering `ps_neighbour`, the supervisor's data. Grant only `ps_scratch` and `z_libc_partition` (R3, R4): Zephyr lets a user thread use its code and its own stack without a grant.

# Level 2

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
