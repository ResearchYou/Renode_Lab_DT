# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 29)
Read the starter first: ps_pure.c is all placeholders, supervisor.c is an empty loop, plugin.c shows the kinds. Then skimmed problem.md. This is Zephyr, not Cube/HAL, so no HAL_ names here; the kernel calls table in problem.md gives me the exact APIs (source: problem.md "Kernel calls you need"). Filled in all six pure functions and wrote the whole supervisor in one go: static scratch/stack partitions plus z_libc_partition in a domain, fresh K_USER thread per job with K_INHERIT_PERMS, granted box_done/run_done, fault handler answers FAULT immediately and gives run_done, held command starts at 500 and updates only on OK. Also kept ps_neighbour and ps_far as externs but did not put them in any partition. Expect: build and host-tests green, most run checks green. Might be something with the stack partition alignment or the libc header. Feeling: confidence 3/5, curiosity about the Zephyr domain stuff, annoyance at the typing-time cost.

## Block 1, after run 1 (~min 32)
Result: 25/25, all 12 checks green on the first try. Build and 105/105 host cases passed, run reached 6.3 s, npriv=1, all walls held, faults reported correctly, restart and heartbeat fine.
Feeling: confidence 5/5, very satisfied; honestly expected a fight with k_mem_domain_init or the libc partition. The Zephyr API is not as bad as I thought once the domain is built from static partitions, though I still miss a real debugger and CubeMX. Next: nothing left to fix at level 1, done.
BLOCK DONE