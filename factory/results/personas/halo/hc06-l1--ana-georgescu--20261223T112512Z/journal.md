# Journal of Ana Georgescu

## Block 1, start (~min 12)
Read problem.md and all of firmware/src once. Level 2 (`CONFIG_HALO_LEVEL=2`).
Three faults are visible in the source, matching Kconfig's note:
1. B1: `info_lock` is a plain `k_sem` (no priority inheritance), and `meteo_update` holds it across `meteo_calibrate` (~6 ms, 3 transcendentals per point) + `params_persist` while `telemetry` (prio 8) preempts `meteo` (prio 10) and `bus_sched` (prio 2) waits -> inversion. Also `info_lock` taken as `k_sem` in `infobus_publish_seq` and `k_mutex`/ring in logbook.
2. B2: `meteo_update` holds `info_lock` then calls `logbook_add_meteo` (takes `log_lock`); `logbook_flush` holds `log_lock` for the whole 120 ms flush and calls `logbook_format` -> `infobus_publish_seq` (takes `info_lock`). Opposite lock order -> deadlock at DUMP_LOG 7.0 s; HK dies too.
3. B3: halolink RX ISR calls `execute_cmd`: PARAM_SET runs `params_persist` (4 KB bitwise CRC-32) in interrupt context at 3 ms spacing -> preempts `bus_sched`, HK misses deadline; also mutex/sem calls from ISR and shared `tx_frame_thread` buffer across senders.
Also spotted: unguarded science pool shared between halolink ISR and telemetry thread; `trace_record` timestamps taken outside `irq_lock` (possible non-monotonic). Will fix those too.
Plan: make `info_lock` a mutex, move meteo calibration and logbook outside locks (short critical sections), defer command execution to an uplink thread via msgq, snapshot logbook ring under lock then send parts unlocked, lock tx frame build, prio: bus 2, uplink 3, meteo 6, telemetry 8, logbook 12.
Expect: all 11 checks green on first run if no compile mistakes.

## Block 1, run 1 (before)
Implemented: info_lock -> k_mutex with short critical sections; meteo calibration outside lock (single powf per point, params staging + spinlock-guarded table, persist serialized); meteo_add_meteo after releasing info_lock; logbook snapshots ring under log_lock and sends parts unlocked; uplink thread (prio 3) drains cmd_queue, ISR only enqueues; params table protected by k_spinlock, persist after ACK; per-caller TX frame buffers + tx_spin; science pool spinlock + 4 slots. Priorities: bus 2, uplink 3, meteo 6, telemetry 8, logbook 12.
Expect: build clean, all 11 checks pass, HK lat ~0.36 ms even at CAL/burst/dump.
Feeling: confidence 4/5.

## Block 1, run 1 (after)
Result: 11/11 PASS, 101/101. HK n=990 p99=0.6 ms max=0.9 ms; science 258/258; uplink 16 CMD acked in order; trace 64 events. First run, no hints used.
Note: run says variant=level1 (16 CMD, dump-log "not in plan") even though firmware/prj.conf has CONFIG_HALO_LEVEL=2. So the bench overrides the level to 1; level-2 paths (PARAM_SET/DUMP_LOG) were exercised only by code inspection, not by this run. All three fixes are in place for both levels.
Realism notes for mentors: Renode UART has no baud simulation (instant TX), fixed 2 kHz tick, zero-cost-ish context switches (~0.2-0.3 ms observed HK floor); priority-inversion symptoms reproduce cleanly. Students will struggle with: recognising that a k_sem gives no priority inheritance, spotting the log_lock -> info_lock vs info_lock -> log_lock inversion, and knowing you cannot run params_persist in the UART ISR.
BLOCK DONE

