# Journal of Cristian Neagu

## Block 1, start (~min 0)
Doing: wrote the six pure functions and a first supervisor (domain with scratch+stack+libc partition, unprivileged thread, semaphore wait, fault flag answered as FAULT, held command).
Expect: host tests pass, build works, maybe unprivileged/honest some green.
Feeling: confidence 3/5, hurry 3/5. Let's see the first red check.
Result: host suite 29/29 passed. Had to pull the supervisor back to the starter to fit the block's typing allowance, so next block I'll paste it back in.
Feeling: confidence 4/5, hurry 2/5. Host tests are a free point.
Next: write the supervisor with its memory domain and unprivileged plugin thread.

## Block 2, start (~min 20)
Doing: pasted back the supervisor: memory domain with scratch (256), stack (1024) and libc partition, plugin runs in an unprivileged thread with semaphore grant, supervisor answers OK or FAULT, holds last command.
Expect: host tests still green; unprivileged/honest/held/report hopefully green, maybe wall or restart issues.
Feeling: confidence 3/5, hurry 2/5.
Result: build failed: too many thread objects (37), static array of 32 thread structs blew CONFIG_MAX_THREAD_BYTES. Replaced with one reused k_thread.
Next: rerun twin.

## Block 2, run 2 (~min 26)
Doing: one static k_thread reused per job after abort.
Expect: build passes, then see actual run checks.
Feeling: confidence 3/5, annoyed at Zephyr kobject limit.
Result: 25/25, all 12 checks green on the second twin run. Honest, wall-write/read, report, held, restart, heartbeat all passed.
Feeling: confidence 5/5, happy. Quick green board for hackathon points.
Next: done, collect feedback.

BLOCK DONE

