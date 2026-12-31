# Journal of Ana Georgescu

## Block 1, run 1 (~min 0)
Doing: read problem.md and the given files once. Wrote the six pure functions (source: problem.md "The pure functions") and a first supervisor: unprivileged thread on ps_plugin_stack, memory domain with scratch (256 B), stack (1024 B) and z_libc_partition, two semaphores granted to the thread (done for the plugin, event for wrapper/fault), holder command 500, fault info copied in ps_on_fault.
Expect: host tests green, build clean, most checks green.
Result: host 29/29 ok. Twin build failed: `z_libc_partition` undeclared even though I included <zephyr/app_memory/partitions.h>. Interesting — in this Zephyr tree that header does not expose it to my translation unit.
Feeling: confidence 4/5, frustration 1/5. Small API/header mismatch, not a design issue.
Next: declare `extern struct k_mem_partition z_libc_partition;` directly and rerun.

## Block 1, run 2 (~min 4)
Doing: declared z_libc_partition extern and included app_memdomain.h only. Rebuilt.
Expect: build now gets past supervisor.c.
Result: new build error: k_mem_domain_init argument 3 incompatible, expects `struct k_mem_partition **`, Zephyr 4.4 changed the API to an array of partition pointers. Also confirms new API stores pointers, so partitions must have static storage.
Feeling: confidence 4/5, frustration 2/5. Zephyr 4.4 API drift from older examples; students will hit this too.
Next: use static k_mem_partition structs and a static pointer array, rerun.

## Block 1, run 3 (~min 8)
Doing: static scratch_part (256 B at ps_scratch), stack_part (1024 B at ps_plugin_stack), pointer array {&scratch_part, &stack_part, &z_libc_partition}; k_mem_domain_init with that.
Expect: full build, all checks green.
Result: PASS 25/25, 12/12 checks, simulation 6.4 s virtual, 9.1 s CPU. All R1-R9 green including wall, report, held, restart, heartbeat.
Feeling: confidence 5/5, frustration 0/5. Clean pass on the first executable run.
Notes for mentors: the Zephyr 4.4 `struct k_mem_partition *parts[]` API and `z_libc_partition` header availability were the only two build stumbles; the MPU/domain model itself is exactly the standard Zephyr one. Stack partition must cover the whole 1024-byte declared object (0x400 aligned in .user_stacks), not the reduced usable stack size. Fault handler does only copies + k_sem_give, so it never waits. Remaining realism caveat: the twin does not model the MSTKERR stacking fault on overflow, as stated in the README.

BLOCK DONE