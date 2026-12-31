# Journal of Sofia Martins

## Block 1, start (~min 0)
Read `problem/problem.md` and `renode/README.md` fully. I took notes on the definitions.
Things that are clear: `ps_region_size` is the next power of two, minimum 32; legality means
power of two >= 32 and base a multiple; `ps_layout_ok` rejects illegal grants and any byte
overlap with kept ranges, but touching is allowed; `ps_classify` maps 16..21 to PS_MEMORY,
3 to PS_OBJECT, 2 to PS_STACK, rest PS_OTHER. For level 1 `ps_after_fault` must always return
0..100 ms and never quarantine, so I will return 50 ms; `ps_release` does nothing at level 1.

I noted some wording I must not guess about: the table of jobs lists only six kinds, but
the intro also mentions "never returns / returns nonsense / changes its answer". The text
says level 2 is not used here and "every plugin run ends by itself or in a fault", so I
trust the level-1 jobs table for now.

Doing: write `src/ps_pure.c` with the five judged functions and an empty `ps_release`.
Expect: host sample suite goes green.
Result: `check` green, 29 cases, 0 failed. The typed-lines counter showed 35 lines; the block will cost about 23 minutes instead of 20, so I stop here.
Feeling: confidence 4/5, frustration 1/5. The mathematics was straightforward, though C's `uintptr_t` and `uint64_t` casts needed care to avoid overflow in the layout overlap test.
Next: design `src/supervisor.c`: memory domain, unprivileged plugin thread, wait for completion or fault, answer, hold command. I need to check the exact domain/partition macros carefully before typing.

## Block 2, before run 1 (~min 23 + typing)
Wrote `src/supervisor.c`: one memory domain with scratch (256 B), the whole stack object
(`K_THREAD_STACK_SIZEOF`), and `z_libc_partition`; one semaphore granted to the thread.
Each job creates a `K_USER` thread at priority 5 (below the control loop), fills the box,
waits on the semaphore (given either by the plugin or by `ps_on_fault`), answers OK and
saves `last_cmd`, or answers FAULT with `ps_classify`, address and thread. `ps_command`
just returns `last_cmd` (starts at 500), `ps_on_fault` only stores and gives the semaphore
(no waiting). I added a 1 ms sleep after a fault so the fatal path finishes aborting the
old thread before reusing its stack object.
Expect: build succeeds; `host-tests` green; unprivileged/honest/wall/report/held/restart
should be exercised. I am unsure whether the stack partition size/alignment will be
accepted and whether `z_libc_partition` is visible with this config.

## Block 2, run 1 result
Hit a build error at `arm_mpu_v7m.h`: the `K_MEM_PARTITION_DEFINE` alignment static
assertion was not constant when I passed a symbol address. I kept the macro but set the
start to 0 in the definition and assigned the real `ps_scratch`/`ps_plugin_stack` starts
at runtime before domain init (I worried the macro might reject the assignment, but it
compiled).

## Block 2, run 2 result
All 12 checks green, 25/25 points: build, host-tests, trusted-inputs, run-completes,
unprivileged, honest, wall-write, wall-read, report, held, restart, heartbeat.
Feeling: confidence 5/5, relief. The C plumbing took two attempts; the memory-domain and
semaphore logic matched the equations I had in mind. The only confusing moment was the
`K_MEM_PARTITION_DEFINE` static assertion, because the problem statement lists the macro
without warning that the start argument must be a compile-time constant expression.
Next: the session is passed; write feedback when the harness asks.

BLOCK DONE