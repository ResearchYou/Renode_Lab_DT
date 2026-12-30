# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md, halo.h, main.c, bus_sched.c, infobus.c, meteo.c, uplink.c, logbook.c, params.c, telemetry.c and the three HALO-6 incident extracts. Level 2.

First pass on the starter, notes for mentors:
- `info_lock` is a `k_sem`, not a mutex: no priority inheritance. `meteo` (prio 10) holds it across the 13 ms CAL and snapshot computation, while `bus_sched` (prio 2) needs it for every HK. `telemetry` (prio 8) preempts the lock holder during science blocks -> unbounded inversion; incident b1-cal shows HK jumping to ~10 ms/20 ms.
- Lock cycle: `meteo_update` holds `info_lock` and calls `logbook_add_meteo` -> takes `log_lock`; `logbook_flush` holds `log_lock` and `logbook_format` -> `infobus_publish_seq` takes `info_lock`. Opposite order = deadlock (b2-dump: HK stops at 706 ms and stays silent). Also `logbook_flush` holds `log_lock` across 40 ms sleeps for ~120 ms.
- Command handler executes in the halolink ISR: 16-command bursts at ~41 us, PARAM_SET calls `params_persist()` (4 KB bitwise CRC-32) in ISR, TRACE builds 513-byte frame in ISR. ACK after execution must keep param_crc ordering.
- Realism note: `infobus.c` claims an in-place update under `info_lock` is safe; a plain copy on real M4 would need the lock around snapshot copy too. Starter uses sem for info_lock despite the comment "the lock". Also `params_persist` one-bit-at-a-time CRC-32 in ISR is odd for production but plausible as a lab fault.
- Recovery from an SCI is done in ISR via memcpy 1 KB, acceptable.

Plan: run untouched starter once to get the baseline report/latencies, then fix:
1. `info_lock` -> `k_mutex` (priority inheritance) and shrink meteo critical section (compute model/CAL outside the lock, only publish/commit under it).
2. Break the lock cycle and shorten `log_lock`: copy logbook ring under `log_lock`, release, then format/send with sleeps outside; remove nested info_lock/log_lock.
3. Move CMD execution (and TRACE/ACK) from the ISR to a dedicated high-priority uplink thread below `bus_sched`; queue CMDs from ISR; make `cmd_count`+`param_crc` snapshot atomic with HK reads; keep params/cal table locking short and consistent.

## Block 1, run 2 (~min 20)
Baseline run confirmed: late HK from CAL at 3.1 s (~10-23 ms), deadlock at DUMP_LOG 7.0 s kills HK from frame 693, second pass science missing, CAL at 8.5 never serviced (ACK param_crc stale at id 173/176).
Doing: applied the three fixes:
- info_lock is now a k_mutex; meteo computes snapshot and CAL outside it, publishes only under the lock; params tables guarded by a short spinlock with local copy for CRC.
- logbook_flush copies the ring under log_lock then releases it; formats/sends without holding log_lock; logbook_format no longer nests info_lock under log_lock (no lock cycle).
- CMD frames are queued by halolink ISR; new uplink thread at prio 4 executes them, counts commands, logs and ACKs in order. cmd_count/param table update share info_lock with bus_sched's HK snapshot. PARAM_SET persistence stays outside the lock.
Expect: HK latency back near 0.4 ms, no deadlock at 7.0 s, all 258 science blocks, CAL at 8.5 within 250 ms.
Feeling: confidence 4/5, frustration 1/5. The faults were textbook and matched the HALO-6 incidents.

## Block 1, run 2 result (~min 30)
Result: all 12 checks pass, 102/102. HK p99/max 0.7 ms (max 0.719 ms in science pass 2, CAL windows ~0.57 ms). 258/258 science blocks, 176 CMD ACKed in order with correct crc/status, both DUMP_LOG complete with HK continuing, 7 TRACE replies. No fault broke while fixing the others.
Feeling: confidence 5/5, frustration 1/5. Clean result, no hint needed.

Mentor notes (realism / what students will struggle with):
- The three faults are realistic in shape: priority inversion via k_sem used as a lock, AB-BA deadlock between info_lock and log_lock (one side hidden inside logbook_format), and heavy work in a UART ISR with no PI on the lock. The task statement writes "the lock" while the starter uses k_sem; students who read code rather than term list will get there.
- What students will struggle with: (1) seeing that `logbook_format` takes info_lock while `logbook_flush` holds log_lock, and that meteo holds info_lock and then calls logbook_add_meteo; (2) preserving `cmd_count`/`param_crc` atomicity with HK when moving command execution out of the ISR; (3) keeping CAL within the 250 ms window while telemetry takes 8-12 ms of every 20 ms; (4) noticing `logbook_flush` holding log_lock across 40 ms sleeps.
- Realism notes: `info_lock` as a binary semaphore in the starter conflicts with the comment that a lock is needed, but that is exactly the bug. `params_persist` computing CRC-32 bit-by-bit inside the RX ISR is a bit contrived; on a real product it would normally be deferred/optimized, but it fits the "heavy ISR" theme. Renode's 100 us quantum makes short unlocked snapshot copies look atomic, as the problem states; I kept the snapshot copy under the mutex anyway.
- Trace/LOG heavy replies through a 12 KB TX ring from threads worked; moving TRACE to the uplink thread at prio 4 still met the 64-event pairing/recent constraints.

BLOCK DONE