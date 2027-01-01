# Journal of Darius Stan

## Block 1, start (~min 0)
Doing: skimmed the examples in problem.md and filled in the six functions in src/ps_pure.c: region size rounding up to power of two >=32, legality checking size power of two and base multiple, layout overlap check with uint64 ends, classify the reason numbers, after_fault returns 0, release does nothing.
Expect: host tests all green.
Result: ran `check`, 29/29 passed, exit 0. Took 32 typed lines, so block cost 32 min.
Feeling: confidence 5/5, frustration 1/5. This part is like Python, easy. The C stuff (supervisor.c) looks scary, all pointers and Zephyr words.
Next: block 2, look at supervisor.c and try to start the plugin as an unprivileged thread with a domain.
BLOCK DONE

## Block 2, run 1 (~min 35)
Doing: wrote supervisor.c from problem hints: a memory domain with 256-byte scratch and 1024-byte stack partitions plus z_libc_partition, an unprivileged user thread per job, semaphore grant, answer OK/FAULT from main, held command starts 500 and updates on OK, ps_on_fault just records and gives sem.
Expect: build maybe errors; if builds, unprivileged/honest/report/held should go green and wall jobs fault.
Feeling: confidence 2/5, frustration 3/5. Lots of Zephyr names I am copying without fully knowing them.
Next: run-twin and read the first failing check.

## Block 2, run 1 result (~min 40)
Result: first submit, 25/25, all 12 checks green! Even the wall-read and wall-write jobs just faulted as expected, fault report had right address and thread.
Feeling: confidence 5/5, frustration 1/5. Honestly surprised it worked first try; C was less scary than I thought once I copied the kernel call names from the statement.
Next: done. Session passed.
BLOCK DONE