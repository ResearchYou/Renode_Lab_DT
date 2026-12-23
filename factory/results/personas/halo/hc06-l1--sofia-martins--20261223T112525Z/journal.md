# Journal of Sofia Martins

## Block 1, before run 1 (~min 0-12)
First read problem.md, halo.h, main.c and the incident extracts. Level is CONFIG_HALO_LEVEL=2 (hackathon), so all 11 checks including DUMP_LOG and PARAM_SET burst are in the plan.
Equations / notes:
- SYNC every 10 ms from 0.1 s, HK deadline 2.0 ms after SYNC; latency p99 <= 1.0 ms, max <= 1.8 ms.
- Thread priorities (lower number = higher priority): bus_sched 2, uplink ISR, telemetry 8, meteo 10, logbook 12.
- CAL work ~6 ms of CPU, meteo publishes every 100 ms. logbook flush ~120 ms, parts every 40 ms.
- Snapshot: meteo_chk = CRC-16/CCITT-FALSE over meteo_seq, meteo_t_ms, pressure_pa, temp_cdeg (12 bytes). param_crc = CRC-16 over 256 bytes of param_table.
- PARAM_SET arg = (index u8 << 24) | (value u24), index < 64.
Undefined / unclear wording I noticed:
- "u24" and "u8" are not in the glossary; I read them as unsigned integers of 24 and 8 bits.
- "cdeg" in temp_cdeg is not in the glossary; from context (T - 273.15)*100, it means hundredths of a degree Celsius.
- "CRC-16/CCITT-FALSE" only gives poly and init; the problem says frame layout, and halo.h says receiver resynchronises on 0xA5. I know CRC from the statement only.
- The hint list mentions CAL, "lock", "critical section", "priority assignment" - terms I mostly do not know yet; I will guess from context as I go.

Doing: running untouched starter once, as problem.md "Where to start" says, to see failed checks and report.
Expect: hk-deadline, hk-latency fail; level 2 also dump-log and no-safe-mode maybe fail.

## Block 1, run 1 (~min 15)
Result: build/boot pass. Only hk-deadline and hk-latency fail: late frames 302 (20.6 ms), 303 (10.7 ms), 304+ (~10.4 ms), and frame 990 missing. p99=11.1 ms, max=24.0 ms. Other 9 checks pass.
But the report says variant=level1 and only 16 CMDs, no DUMP_LOG, even though prj.conf says CONFIG_HALO_LEVEL=2 and Kconfig default is 2. This seems contradictory; I will trust the report (level 1) but note it as confusing.
Looking at output/bc_evidence.log: before 3.1 s HK latency is ~0.36 ms. At CAL 3.1 s, HK 302 is 20.65 ms late; then every HK stays ~10.4 ms late until the end, always for the previous SYNC frame (frame 302 answered after sync 304 arrived). So after the stall the SYNC queue never empties.
From reading main.c/bus_sched.c: sync_tick is a k_sem with max count 1, but each SYNC calls k_sem_give; several SYNCs arriving while bus_sched is blocked collapse into one give, while bus_sync_take removes only one frame per loop. Hypothesis (a): binary semaphore loses wakeups, leaving permanent backlog — this is "the lock is not your only problem".
From the glossary (source: problem.md Glossary): a plain semaphore k_sem does not inherit priority, a mutex k_mutex does; priority inversion is a high-priority thread waiting on a lock held by a low-priority thread while a medium-priority thread preempts the holder. info_lock guards the meteo snapshot and is a k_sem; meteo (prio 10) holds it during CAL (~5-6 ms of math) while telemetry (prio 8) preempts it. bus_sched (prio 2) waits on info_lock. That matches the 20 ms stall at CAL. Hypothesis (b): priority inversion + long critical section in meteo.c.
Also Kconfig help says level 1 ships B1 (priority inversion on info_lock).
Plan: (1) make info_lock a k_mutex so priority inheritance works; (2) move CAL and model computation outside info_lock, and release info_lock before logbook_add_meteo so lock hold is tiny; (3) give meteo a priority above telemetry? For now test lock+critical section first, plus drain the SYNC queue per wakeup.
Feeling: confidence 2/5, frustration 2/5. The timing graph is clear, but the level=1 vs CONFIG_HALO_LEVEL=2 mismatch confuses me.

## Block 1, run 2 (~min 27)
Doing: changed info_lock from k_sem to k_mutex in log_share.h/main.c and updated its take/give in bus_sched.c, meteo.c, infobus.c so it inherits priority. Moved CAL and the snapshot math out of info_lock in meteo_update; info_lock now only wraps infobus_publish_locked, and logbook_add_meteo is called after unlocking. In bus_sched_thread I loop bus_sync_take until the queue is empty on each sync_tick, so a collapsed semaphore count cannot leave a permanent backlog.
Expect: HK no longer stalls 20 ms at CAL, and the permanent ~10.4 ms lag disappears; all 11 checks pass (science/meteo/uplink unchanged).
Feeling: confidence 3/5, frustration 1/5. The changes are small and match the lock/queue reasoning.

## Block 1, after run 2 (~min 30)
Result: all 11 checks PASS, 101/101. hk-deadline: no HK over 2.0 ms; hk-latency: n=990 p99=0.6 ms max=1.1 ms. Every other check (build, boot, meteo_chk, meteo-fresh, science, uplink, dump-log not in plan, no-safe-mode, trace) also PASS.
Feeling: confidence 5/5, frustration 1/5. Satisfied that the lock change and the queue drain together fixed both the CAL stall and the permanent 10.4 ms lag.
Note for feedback: the mismatch between prj.conf (CONFIG_HALO_LEVEL=2) / Kconfig default 2 and the run report saying variant=level1 is still unexplained; I followed the report. Also "u24" and "cdeg" are not defined in the glossary, though I inferred them.
BLOCK DONE