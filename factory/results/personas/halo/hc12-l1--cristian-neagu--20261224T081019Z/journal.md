# Journal of Cristian Neagu

## Block 1, run 1 (~min 0)
Sat down, skimmed problem.md and the source (didn't reread anything). Ran the untouched starter first to see what's red. hk-deadline and hk-latency fail: first late frame is 302, which is ~3.0 s, the first CAL. Frames 303-313 late by 10-13 ms too. Looks like the meteo task holds info_lock while doing the big calibration rebuild, and bus_sched (prio 2) blocks on that lock waiting for the 13 ms CAL (plus telemetry preempting meteo). The snapshot is also updated in place under the lock but that part passes. Plan: build/commit the cal table outside info_lock, only take the lock for a tiny snapshot publish, and do the snapshot math before locking. Also logbook_add_meteo after releasing the lock.
Expect: CAL windows stop being late, p99 drops below 1 ms.
Feeling: confidence 4/5, mildly annoyed it's 2 a.m. but this looks like a quick win.
Next: edit meteo.c and run.

## Block 1, run 2 (~min 8)
Doing: moved snapshot computation and meteo_calibrate outside info_lock in meteo_update; info_lock now only wraps the publish stores. logbook_add_meteo after unlock.
Expect: late frames at 302+ gone, p99 under 1 ms.
Feeling: confidence 4/5, curious if telemetry preemption still shows up in the latency table.
Next: run and read first red check.

## Block 1, run 2 result (~min 14)
Result: huge improvement. Only frame 941 is late, by 2.0 ms; p99 0.9 ms, max 2.0 ms. Everything else green.
Feeling: confidence 4/5, annoyed by one single frame at 9.4 s during the tail of science pass 2.
Next: info_lock is still a k_sem (no priority inheritance), so meteo (prio 10) can be preempted by telemetry (prio 8) while holding it and bus_sched (prio 2) waits. Switch info_lock to a k_mutex and also move params_crc/counters out of the locked section in send_hk.

## Block 1, run 3 result (~min 20)
Result: still exactly frame 941 at 9.49-9.50 s, 2.016 ms. Mutex/priority inheritance didn't change it. Checked results.json: point is at 9.49 s, right at the 9.5 s TRACE request. The TRACE is built and sent inside the halolink ISR (trace_collect + 513-byte frame), which blocks everything including HK for ~1.4 ms extra.
Next: move the TRACE build/send + ACK to a trace_thread woken by trace_tick. ISR just stores the id and gives the sem.

## Block 1, run 4 (~min 23)
Doing: deferred TRACE to a prio 6 trace thread.
Expect: frame 941 back under 1 ms and all 11 checks green.
Feeling: confidence 5/5, ready for pizza.
Next: run.

## Block 1, run 4 result (~min 28)
Result: 101/101, all 11 checks green. p99 0.7 ms, max 1.1 ms.
Feeling: great, quick win. 4 runs total. The surprise was TRACE in the ISR, not the lock.
BLOCK DONE

