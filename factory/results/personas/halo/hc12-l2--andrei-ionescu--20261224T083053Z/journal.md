# Journal of Andrei Ionescu

## Block 1, run 1 (~min 8)
Doing: skimmed the starter first (main.c, bus_sched.c, uplink.c, meteo.c, params.c, logbook.c, infobus.c, halo.h) then forced myself through problem.md/LEVEL.md. Level 2. Ran the untouched starter.
Result: 48/101, 4 failed: hk-deadline, hk-latency, dump-log, no-safe-mode. Everything science/uplink/trace already green. Incident files show HK latency ~10.4 ms after the burst and missing HK right after DUMP_LOG at 7.0 s.
Feeling: confidence 3/5, frustration 2/5. The code is small. I already see it: meteo holds `info_lock` (a plain semaphore, no inheritance) across the whole 13 ms CAL, and `meteo_update` calls `logbook_add_meteo` while holding it, while `logbook_format` takes `info_lock` under `log_lock` -> classic lock-order inversion plus a plain semaphore.
Next: pull CAL and all the heavy compute outside `info_lock`, make publish a tiny critical section, stop taking `info_lock` from `logbook_format`, and stop holding `log_lock` across the 40 ms LOG part sleeps. Also guard the shared TX frame buffer between telemetry and logbook.

## Block 1, run 2 (~min 20)
Doing: rewrote meteo_update to compute snapshot and run CAL outside info_lock, publish only the 5 field stores under the lock, and log the meteo event after unlocking. infobus_publish_seq now just reads the volatile seq (single aligned 16-bit read on M4). logbook_flush formats all parts under log_lock then releases it before sending/sleeping. Added a mutex around the shared non-ISR TX frame buffer.
Expect: HK latency collapses to ~0.35 ms through CAL/science; dump-log sends 3 parts and `last` on part 2; no deadlock at 7.0 s.
Result: 66/101; dump-log and no-safe-mode green, hk-consistent green. Only two HKs late: frame 741 by 6.8 ms (the 5 TRACE cmds at 7.4995 s) and frame 941 by 2.0 ms (TRACE at 9.5 s). Max 6.8 ms, p99 1.0 ms.
Feeling: confidence 4/5, frustration 1/5. The lock theory was right. The TRACE burst executes in the halolink ISR (trace_collect does irq_lock + O(n^2) window search + 513-byte frame CRC), so it stalls every thread including bus_sched.
Next: stop executing commands in the ISR. Queue CMDs to an uplink worker thread at prio 3 (below bus_sched 2, above telemetry 8), keep ACK order, and make PARAM_SET+ACK atomic w.r.t. bus_sched with k_sched_lock; do the heavy params_persist CRC32 after the ACK.

## Block 1, run 3 (~min 27)
Doing: added CMD ring + cmd_tick worker thread and moved execute_cmd out of halolink_isr; uplink tid in trace map; ACK build/param_set protected only by sched lock briefly, params_persist after ACK.
Expect: HK stays <1 ms through both TRACE bursts, all 11 checks pass.
Result: 101/101, all 11 checks pass. p99 0.6 ms, max 1.1 ms, 990/990 HK, 258/258 science, 135 CMD acked, both DUMP_LOGs complete.
Feeling: confidence 5/5, satisfaction 5/5. Three runs, no hints, done in under half an hour.
Next: session complete.

BLOCK DONE