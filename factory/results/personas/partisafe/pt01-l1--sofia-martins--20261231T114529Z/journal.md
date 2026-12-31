# Journal of Sofia Martins

## Block 1, start (~min 0)
Read `problem/problem.md` and the headers. I am taking notes on the wording first, as usual.

- "MPU", "MMFAR", "PS_MEMORY", "PS_OBJECT", "PS_STACK", "PS_OTHER" are defined in the Terms and constants table.
- "TOCTOU" appears in `plugin.c` (`o->kind == TOCTOU`) but is not explained in the problem statement; I will note it as an undefined abbreviation.
- "domain", "partition", "grant", "kernel object": explained in Terms, but I have never used Zephyr, so I do not yet understand how to write them in code.
- "PS_LEVEL" is mentioned in `test_pure.c`, level 1 here. The pure-functions table says waits are 0..100 ms and quarantine is level 2 only.

The maths for the pure functions is clear from the table (smallest power of two >= max(32, len); power-of-two legality; interval overlap; reason ranges). I will write down the interval rule before coding:
two half-open intervals [a, a+s) and [b, b+t) share a byte iff a < b+t and b < a+s.

I will implement `src/ps_pure.c` first and run `check` to see the host suite.

## Block 1, check 1 (~min 18)
Doing: wrote `ps_region_size` (loop doubling from 32), `ps_region_legal` (size >= 32, power of two via `size & (size-1)`, base divisible by size), `ps_layout_ok` (legal grants and no byte overlap with kept ranges using 64-bit ends), `ps_classify` (16..21 memory, 3 object, 2 stack, else other), `ps_after_fault` returns 10 ms, `ps_release` does nothing.
Expect: all sample host tests pass.
Result: `check` shows 29 cases, 29 passed, 0 failed.
Feeling: confidence 4/5, satisfaction high. The maths part was exactly as written. I checked the overlap formula `a < b+t && b < a+s` before typing it.
Next: the supervisor file is the hard part because I do not know Zephyr's memory-domain or thread API. I will read the comments in `supervisor.c` again and take a hint next block if I cannot see where to start.

BLOCK DONE

## Block 2, start (~min 20)
Read the comments in `supervisor.c` and asked the TA for hints.
- Hint 1: says to write the pure functions first (already done) and then "wait for a job, run the plugin in a thread, answer".
- Hint 2: talks about `ps_region_size`; confirms "a length that is a power of two already stays as it is".
- Hint 3: the plugin must be created with the user flag, otherwise it is privileged and the wall does not stop it.

I do not know Zephyr from my course, so I wrote the supervisor from the names in `ps.h` and the description:
domain with three partitions (scratch 256 B, plugin stack 1024 B, `z_libc_partition`), plugin thread created with `K_USER` on `ps_plugin_stack`, grant the completion semaphore, answer each job, remember the last `OK` command in `held_cmd` starting at 500. In `ps_on_fault` I only copy the fault fields and give the semaphore (no take, no sleep).

## Block 2, run 1 (~min 58)
Doing: replaced the stub in `src/supervisor.c` with the supervisor above. I also waited for the plugin thread to finish before reading `box->cmd`, because I saw in `plugin.c` that a TOCTOU job writes `box->cmd` after signalling `done`.
Expect: build succeeds, `host-tests` and `unprivileged` green; faults perhaps reported.
Typing-left said 58 typed lines, 38.7 minutes for this block (almost the 60-line allowance).
Feeling: confidence 2/5, nervous about the Zephyr names and about the block cost.
Next: run the twin.

## Block 2, run 1 result (~min 60)
Result: `run-twin` passed all 12 checks, 25/25 points. Build, host tests (106/106 grader cases), trusted inputs, run-completes, unprivileged, honest, wall-write, wall-read, report, held, restart, heartbeat all green on the first twin run. `logs/run-01.log` has the log; the twin was busy for 4 minutes (not counted).
Feeling: relief and surprise, confidence 4/5. I was unsure about the Zephyr names, but the partition sizes and the `K_USER` flag from hint 3 matched what the problem described. The 58 typed lines cost 38.7 minutes, so the block was longer than planned.
Note for the lab: the statement defines MPU/domain/partition but does not mention the Zephyr function names (`k_mem_domain_init`, `k_object_access_grant`, `K_USER`, `z_libc_partition`) anywhere; I could only guess them. Also `TOCTOU` is never explained in `problem.md`, even though it appears in `plugin.c`.
Next: the session ends because the run passed. I will write `feedback.json` when the harness gives its schema.

BLOCK DONE