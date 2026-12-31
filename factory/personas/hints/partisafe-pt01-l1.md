# PartiSafe level 1: hints, from orientation to the last detail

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
