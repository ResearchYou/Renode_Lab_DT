# Journal of Ioana Popescu

## Block 1 start (min 0)
Read problem.md once top to bottom. It is a lot: MPU regions, Zephyr memory domains, user threads, a plugin that misbehaves. I've never used volatile or uint8_t on purpose before, and never configured an MPU. The "Where to start" section says the pure functions first, so I'll do that: ps_region_size, ps_region_legal, ps_layout_ok, ps_classify, ps_after_fault, ps_release. I know binary/hex and power-of-two from discrete math, so those should be doable with shifts and modulo. The wait function: level 1 says always 0..100ms, so I'll just return a small constant.

## Block 1, run 1 (~min 34)
Did: wrote the six pure functions in ps_pure.c (power-of-two sizing, alignment check, overlap with 64-bit ends, classification, wait=10ms, release no-op).
Expect: host tests pass, and the run starts.
Result: build PASS, R9 host tests PASS (105/105), trusted inputs PASS, run completes PASS. But every run check failed because the supervisor just sleeps: "job 1 never answered", "plugin was not run". 4/25.
Feeling: confidence 3/5, frustration 2/5. I typed 43 lines and it cost me 34.4 minutes instead of 20, I need to watch the line count. I am glad the pure part is green but supervisor.c is empty and the memory domain stuff is new to me.
Next: read the kernel calls in the problem and write a supervisor that starts an unprivileged plugin thread with the box and a domain. Probably need a hint if I get the domain wrong.

BLOCK DONE

## Block 2 planning (~min 34)
Read the kernel-calls table and ps_glue.c carefully. The plugin needs a domain with ps_scratch (256 bytes, not 512, or ps_neighbour leaks in), its stack (1024 bytes), and z_libc_partition. The semaphore needs a grant. The fault handler is given by the harness and calls ps_on_fault; I can answer from there because ps_job_answer doesn't wait. I'll try to write it compactly this time because I went over the pace last block.
Plan: define partitions, create a K_USER thread with K_FOREVER, add it to domain, grant done_sem, start it. Wait on done_sem, join, answer OK and update held command; on fault answer FAULT in ps_on_fault and wake supervisor.

## Block 2, run 2 (~min 73)
Did: wrote supervisor.c with the memory domain, K_USER thread, done_sem, held command and ps_on_fault.
Expect: build, maybe unprivileged and honest green.
Result: BUILD FAILED. Error in arm_mpu_v7m.h line 290: "expression in static assertion is not constant" from K_MEM_PARTITION_DEFINE(part_scratch, (uintptr_t)ps_scratch, 256, ...) and part_stack. The macro's BUILD_ASSERT checks `(uint32_t)(start) & (size-1)` and an address of a variable is not a compile-time constant. Also the twin was busy for 14 minutes waiting.
Feeling: confidence 2/5, frustration 3/5. I lost a lot of time for a compile error, and I was 1 line over the limit and had to squeeze code onto one line. Next time I should not define partitions with the macro if the address is a symbol: make static struct k_mem_partition and fill start/size at runtime, keeping .attr = K_MEM_PARTITION_P_RW_U_RW in the initializer. Search light: maybe hint 2 about region size not needed yet.

BLOCK DONE

## Block 3, run 3 (~min 94)
Did: replaced K_MEM_PARTITION_DEFINE with static struct k_mem_partition values and filled start/size at runtime in ps_supervisor (source: compiler error from run 2).
Expect: build passes; maybe some run checks still fail if domain or semaphore grant is wrong.
Result: ALL GREEN, 25/25, 12/12 checks passed. Unprivileged, honest, wall-write, wall-read, report, held, restart, heartbeat all passed.
Feeling: confidence 5/5, relief 4/5. I did not need any hints, though the MPU/domain part took a lot of reading and one compile-error round trip. The lab was interesting once the pure functions were out of the way.

BLOCK DONE