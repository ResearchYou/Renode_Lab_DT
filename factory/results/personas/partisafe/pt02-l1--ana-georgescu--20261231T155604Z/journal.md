# Journal of Ana Georgescu

## Block 1 (~min 0-20)
Read the whole statement, the given Zephyr glue, the plugin and the hardware notes. The task is a standard Zephyr memory-domain exercise: user thread, partitions for scratch and stack, libc partition, semaphore grant. The pure functions are straightforward; at level 1 `ps_after_fault` can return a fixed wait, I chose 50 ms, which is inside 0..100 and leaves room under the 100 ms restart limit.

Wrote all six pure functions (source: problem.md "The pure functions"). `check` gives 29/29 green. Started supervisor.c: two static partitions (256 B scratch, 1024 B stack, both naturally aligned), domain, job semaphore, fault handler answering FAULT with classified kind/address/thread, and `ps_command` returning the held command. Still to write the supervisor loop and thread launch; I kept the block at the typing pace.

Feeling: confidence 5/5, frustration 1/5. Realism note for other mentors: on real nRF hardware an unprivileged write to an unmapped address gives a precise BusFault/MemManage with MMFAR; the twin's `ps_glue.c` hard-codes MMFAR only for reasons 16..21, which matches ARM. The `ps_job_wait` timeout in the given glue is fine.

Next: finish `ps_supervisor`, then run the twin.

BLOCK DONE

## Block 2, run 1 (~min 25)
Doing: finished `ps_supervisor`. Per job: reset semaphore and fault flag, copy orders into the box at `ps_scratch`, create the user thread with `K_USER | K_INHERIT_PERMS` on `ps_plugin_stack` at priority 5, grant `job_sem`, add it to the domain (scratch 256, stack 1024, `z_libc_partition`), start it. Wait on `job_sem`; if fault, answer already went out in `ps_on_fault` and I sleep the 50 ms health wait before the next job; else take `box->cmd`, publish `held_cmd`, answer `OK`, abort the plugin thread so the stack can be reused.

Expect: build and host-tests green, unprivileged/honest/wall checks green, fault reports with reason 0x13 and correct MMFAR; restart and heartbeat green. Risk points I'm watching: whether Zephyr needs an explicit text partition for the user thread, and whether the stack partition base really is the linker symbol `ps_plugin_stack`.

BLOCK DONE

## Block 2, run 2 (~min 28)
Result of run 1: build failed in `arm_mpu_v7m.h: BUILD_ASSERT(!((uint32_t)(start) & ((size)-1)))` is not a constant expression because `(uintptr_t)ps_scratch` in `K_MEM_PARTITION_DEFINE` is a relocatable address, not an integer constant. Source: compiler error. The twin cannot judge anything until this builds.
Doing: replaced the `K_MEM_PARTITION_DEFINE` macros with plain `static struct k_mem_partition` initializers (same `.start`, `.size`, `.attr = K_MEM_PARTITION_P_RW_U_RW`), which avoids the static assert while keeping the alignment right: scratch is 512-aligned for size 256, stack follows the 1024-aligned `ps_below`, so it is 1024-aligned.
Expect: build now passes; then the checks run.
Feeling: confidence 4/5, frustration 2/5 — that Zephyr macro is a known wart with linker-symbol bases; on real projects I'd use the same manual struct.

## Block 2, run 2 result (~min 40)
Result: 25/25, all 12 checks green. Build passed, R9 105/105 host cases, twin reached 6.2 s with busy 0.46 %, and R1-R8 all passed. The `ps_on_fault` handler answered before returning and the 50 ms health wait left the next run well inside the 100 ms restart limit. No hints used.
Notes for other mentors / realism:
- The starter exercise is solid and very Zephyr-idiomatic. The only sharp edge is `K_MEM_PARTITION_DEFINE` with a linker-symbol base failing the ARM `_Static_assert`; students will hit that and need to know the manual `struct k_mem_partition` workaround.
- Real hardware difference to flag: on silicon a write below the stack object or into an unmapped MPU region can produce a BusFault/stacking error depending on CCR/MPU config, whereas the twin always presents MemManage reason 0x13 with MMFAR; the problem statement already notes the stacking caveat.
- `ps_after_fault` at level 1 is trivial (fixed 50 ms); students should not add quarantine logic early, but should keep the wait in a single place for level 2.
- The given fatal handler returns to Zephyr for user threads only; that matches the intended design and makes `ps_on_fault` answering + semaphore give straightforward.

Feeling: confidence 5/5, frustration 1/5. The lab is realistic, well specified, and solvable cleanly without hints in about 40 minutes of character time.

BLOCK DONE

