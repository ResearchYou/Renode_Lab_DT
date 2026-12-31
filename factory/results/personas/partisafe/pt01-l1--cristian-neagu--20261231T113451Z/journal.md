# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read problem.md and the given files. There are six pure C functions in ps_pure.c and the supervisor in supervisor.c. I filled in the pure ones quickly (bit twiddling from Go brain): round size up to power of two >=32, legality base multiple of size, layout overlap check, classify reasons 16..21 memory, 3 object, 2 stack. ps_after_fault returns 0 always.

For supervisor: made a memory domain with flash (RX), scratch 256 bytes (RW), plugin stack 1024 bytes (RW) and z_libc_partition. One unprivileged thread per job on ps_plugin_stack, priority 5, suspended until domain+sem grant added. Wait on sem, join thread, then answer OK/FAULT. held_cmd starts 500, updated on OK. ps_on_fault only records globals and gives the sem (no waiting).

Expect: compile might complain about MPU attribute macro names or z_libc_partition. Running check first (free) for host tests.
Result: 29/29 host tests passed. Typing-left ate my block (93 lines, block costs 37 min) because I wrote too much; compacted lines to fit.
Next: run-twin to see if supervisor builds and wall checks pass.
Run 1: build failed: z_libc_partition undeclared. Added extern declaration myself. Running again.
Run 2: build failed: K_SUSPEND undeclared. Switched to K_FOREVER delay then k_thread_start. Running again.
Run 3: 25/25, all checks green. The unprivileged thread in a custom domain with flash/scratch/stack/libc partitions worked; wall-write/read, report, held, restart, heartbeat all passed. Done.
BLOCK DONE