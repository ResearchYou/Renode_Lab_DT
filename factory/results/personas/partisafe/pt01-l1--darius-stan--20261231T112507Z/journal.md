# Journal of Darius Stan

## Block 1, start (~min 0)
Read the problem fast, mostly the examples table. It says start with ps_pure.c, so I did, those look like Python functions anyway. Bit tricks for power of two I sort of remember from Codeforces (x & (x-1)). Wrote region_size with a while loop, legal with modulo by mask, layout with overlap check, classify with ifs, after_fault returns 20 (in 0..100). Source for what each returns: problem.md "The pure functions".
Next: run check to see if the sample tests are green.
Result: all 29 sample cases green, first try. Nice, like passing a Codeforces sample. The typing counter says 35 lines so this block costs 35 minutes, oops, the pure functions were longer than I thought.
Feeling: confidence 4/5, frustration 1/5. At least host-tests should be green, but the C/Zephyr part looks like a lot of hardware stuff.
Next block: look at supervisor.c and figure out how to start an unprivileged thread and memory domain.

BLOCK DONE

## Block 2, run 1 (~min 35)
Doing: filled in supervisor.c from the problem's "Where to start" list and memory of Zephyr userspace calls: domain with scratch (256 bytes) and stack partitions plus z_libc_partition, new K_USER thread per job, grant the done semaphore, wait for sem, answer OK with box->cmd and hold it, or answer FAULT from ps_on_fault using classify/address/thread. Source: problem.md "Where to start" and "What the plugin may reach"; libc partition name I guessed/remembered from Zephyr.
Expect: compile errors maybe on the Zephyr API names; if it builds, honest/held/unprivileged/report maybe green, wall checks maybe not.
Next: run-twin.
Result: run 1 didn't build because k_mem_domain_init didn't like my array pointer, so I switched to k_mem_domain_init(&dom, 0, NULL) and added the two partitions plus z_libc_partition with k_mem_domain_add_partition. Run 2 built and EVERYTHING is green: 25/25, all 12 checks. Honestly surprised, I expected the hardware stuff to be a wall. Waiting on the semaphore and calling k_thread_join fixed the race where the answer could be read before the result.
Feeling: confidence 5/5, frustration 0/5. Cool sim, too much text in the problem though.
Next: done, team gets the points.

BLOCK DONE