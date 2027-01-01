# Journal of Sofia Martins

## Block 1 (~min 0-10)
Read problem.md and the given files carefully. I wrote down what I do not know yet:
MPU (memory protection unit), "memory domain", "partition", "grant", "TOCTOU". The
terms table explains "partition = a region with access attributes in a domain" and
"memory domain = the partitions a thread can reach", so an unprivileged thread only
reaches the partitions I add to its domain. I also do not know Zephyr or Renode.

First task from "Where to start": the six pure functions in `src/ps_pure.c`.
Math notes:
- region size: smallest power of two, at least 32 and at least len. So start s=32
  and double until s >= len. For len=33: 32<33 -> 64. For len=257: 32,64,128,256<257
  -> 512.
- region legal: size is a power of two (size>=32 and size&(size-1)==0), and base is
  a multiple of size (base & (size-1) == 0).
- layout ok: every grant legal and its interval [base, base+size) does not share a
  byte with any kept interval. Touching is allowed: overlap is (g_start < k_end) and
  (k_start < g_end). I use 64-bit sums for ends to avoid wrap.
- classify: reason 16..21 -> PS_MEMORY; 3 -> PS_OBJECT; 2 -> PS_STACK; else PS_OTHER.
- after_fault (level 1): always a wait in 0..100 ms, never quarantines. I return 0
  ms (the rules accept restart at 0 ms and 100 ms).
- release: forgets earlier faults; in level 1 does nothing.

Unclear wording I noted: "the answer is written in one call of ps_job_answer" and
"release flag" are not explained yet, but not needed for the pure functions.
Now typing the pure functions.

## Block 1, check 1 (~min 22)
Doing: implemented ps_region_size, ps_region_legal, ps_layout_ok, ps_classify,
ps_after_fault, ps_release from the definitions above and ran `check`.
Expect: all 29 sample cases pass.
Result: all 29 passed, 0 failed.
Feeling: confidence 4/5, frustration 1/5. The maths was clear; the only surprise is
that my 34 typed lines already cost 22.7 minutes because the pace is 30 lines per
block.
Next block: supervisor.c, memory domain and the plugin thread.

## Block 2 (~min 24-40)
Plan for `supervisor.c` (writing first, then one twin run):
- Domain partitions: `ps_scratch` 256 bytes at `ps_scratch` (the scratch is 256 bytes
  aligned to 512, plugin uses first 200, so 256 is the smallest legal region that
  covers the box and the work area and does not cover `ps_neighbour`), the plugin
  stack 1024 bytes at `ps_plugin_stack` (the whole stack object, as the statement
  says, not the usable part), and `z_libc_partition` from `<zephyr/sys/libc-hooks.h>`.
- All three partitions use attribute `K_MEM_PARTITION_P_RW_U_RW`.
- One semaphore `ps_done` granted to the plugin thread; unprivileged thread created
  with `K_USER | K_INHERIT_PERMS`, delay `K_FOREVER`, then added to domain, granted
  the semaphore, and started. Priority 5, below main and below the control loop.
- For every job: copy the orders unchanged into the box at `ps_scratch`, reset the
  semaphore, start the thread; wait for the semaphore. If `ps_on_fault` ran, answer
  `PS_FAULT` with `ps_classify(reason)`, address and thread. Otherwise take `box->cmd`,
  save it as `held_cmd`, answer `PS_OK`.
- `ps_command` just returns `held_cmd` (initial 500), no waiting.
- `ps_on_fault` only copies the fault, sets a flag and gives the semaphore (no take,
  no sleep) so the supervisor wakes up.

Ambiguity I noted: the "release flag" in `struct ps_job` is never explained for level
1; I ignore it for now (no rule mentions it here).
Now typing supervisor.c.

## Block 2, run 1 (~min 27)
Doing: ran `run-twin` with the new supervisor and the pure functions.
Expect: build and host tests pass; maybe a fault in the first honest job if the domain
or stack size is wrong.
Result: 25/25, all 12 checks PASS on the first run. Build ok, 105/105 host cases,
unprivileged, honest, wall-write, wall-read, report, held, restart, heartbeat all pass.
Feeling: confidence 5/5, frustration 1/5. Surprised it worked immediately; I checked
several times that the domain did not include `ps_neighbour` and that the stack was
1024 bytes, not more.
Next: done, session passed.
BLOCK DONE