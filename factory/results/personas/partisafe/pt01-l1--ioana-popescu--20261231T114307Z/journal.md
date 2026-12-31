# Journal of Ioana Popescu

## Block 1 (~min 0-26)
Read problem.md from top to bottom, then the starter files (ps_pure.c, ps_pure.h, ps.h, plugin.c, ps_glue.c, main.c, test_pure.c, renode/README.md).
Did: implemented the six functions in ps_pure.c: region size rounds up to power of two >=32; legality checks power of two >=32 and base multiple; layout checks each grant legal and no byte overlap with kept ranges; classify maps 16..21 to MEMORY, 3 to OBJECT, 2 to STACK; after_fault returns 10 ms; release does nothing. (source: problem.md "The pure functions" and examples E1-E4)
Expect: host-tests green.
Result: `check` ran 29 cases, all 29 passed. host-tests is green. (The tool said 33 typed lines this block, 26.4 session minutes.)
Feeling: confidence 3/5, relief 4/5. The pure functions were clear from the examples, but supervisor with memory domains and threads sounds harder.
Next: read prj.conf/CMakeLists and any board files, then write supervisor.c.
BLOCK DONE

## Block 2 (~min 26-66)
Read prj.conf, CMakeLists.txt, board overlay listing. Wrote supervisor.c: a memory domain with flash code region (1 MiB RX), 256-byte scratch, plugin stack, z_libc_partition; K_SEM_DEFINE for done; create a K_USER thread per job at priority 7, add it to domain, grant semaphore, poll with k_sem_take K_MSEC(1) and answer OK, update last_cmd; ps_on_fault copies fault info (fault answer code deferred to next block because I hit the 50-line block limit and had to trim).
Expect: build and maybe unprivileged/honest.
Result: build failed: `struct k_mem_partition` has no member `attrs`, did you mean `attr`? 1/25 nothing else ran.
Feeling: confidence 2/5, frustration 3/5. I wrote the field name from memory and lost a whole run on a typo, and the typing limit made me rip out the fault code I had just written.
Next: rename attrs to attr in the three partitions, restore fault_pending and the fault-answer branch, rerun.
BLOCK DONE

## Block 3 (~min 66-86)
Did: renamed `attrs` to `attr` in the three k_mem_partition initializers (source: compiler error from run 1); restored fault_pending=0 before each job, the `if (fault_pending)` answer branch with PS_FAULT and ps_classify(f.reason)/f.address/f.thread, and fault_pending=1 in ps_on_fault.
Expect: build passes and most checks green.
Result: PASS 25/25, checks 12/12. All checks green on the second twin run: build, host-tests, trusted-inputs, run-completes, unprivileged, honest, wall-write, wall-read, report, held, restart, heartbeat.
Feeling: confidence 5/5, relief 5/5, slight frustration that one field-name typo cost a run. The lab was mostly clear once I followed the "Where to start" steps, but userspace memory-domain details (z_libc_partition, k_object_access_grant) were new to me and I would not have known them without the hints and starter comments pointing at "the domain lacks the libc partition".
Next: session passed; write feedback if asked.
BLOCK DONE