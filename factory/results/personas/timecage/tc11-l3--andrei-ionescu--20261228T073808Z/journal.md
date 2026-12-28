# Journal of Andrei Ionescu

## Block 1, run 1 (~min 18)
Doing: read the starter first, skimmed problem.md after. Level 3 means a stuck `cage_step` never returns, so the step-counting `work()` loop is useless for it. I replaced it with a high-priority monitor thread (K_PRIO_COOP(0)) waking every tick, reading each active job's thread runtime stats (source: problem.md "The lab's kernel" / CONFIG_THREAD_RUNTIME_STATS), and calling k_thread_abort + cage_overrun + recreate at rel+1 when execution time >= budget_us. All stats reads and thread creates happen from the monitor thread, not an ISR. Job tracks active/rel/base_cycles; normal done clears active. Pure functions untouched.
Expect: build okay, stuck-cut and budget-cut maybe pass; hope monitor overhead doesn't cause deadline misses.

Result: build failed, `incompatible type for argument 1 of k_thread_runtime_stats_get` at line 132. My mistake: threads[j] is a struct, forgot `&`. check passed all 10 host tests.
Feeling: confidence 3/5, annoyance 2/5 (toolchain/API mismatch, but my typo).
Next: fixed `&threads[j]` in stats_get and k_thread_abort. Rerun.

## Block 1, run 2 (~min 20)
Doing: fixed pointer args in monitor.
Expect: build succeeds, see which checks fail.
Result: 38/38, all 16 checks pass on both seeds. Stuck releases cut and restarted cleanly, no critical deadline misses, host tests 68/68. Runtime 22 s per run, well under 80 s.
Feeling: confidence 5/5, satisfaction 5/5. Honestly less painful than expected once I stopped assuming HAL and read the runtime-stats hint in the statement. The monitor-thread + abort approach is what I would do on FreeRTOS too, though there I would use a timer callback feeding a high-priority task.
Next: done; write feedback.

BLOCK DONE