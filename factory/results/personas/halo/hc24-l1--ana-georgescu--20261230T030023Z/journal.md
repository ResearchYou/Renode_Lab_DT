# Journal of Ana Georgescu

## Block 1 (~min 0-4)
Read problem.md, LEVEL.md, halo.h, main.c, bus_sched.c, meteo.c, infobus.c, params.c, uplink.c, telemetry.c, logbook.c, incident b1-cal.txt.
Notes for mentors: starter maps to a textbook priority-inversion + fat critical section.
- info_lock is a k_sem (no priority inheritance). bus_sched (prio 2) blocks on it while meteo (prio 10) holds it, and telemetry (prio 8) preempts meteo. Lock held across 13 ms CAL and across float powf publish.
- After the CAL at 3.0 s, every HK is ~10.6 ms late forever: meteo holds the lock while telemetry (8-12 ms per 20 ms block) starves it; bus_sched waits.
- Also meteo_update takes info_lock then logbook_add_meteo takes log_lock, while logbook_flush takes log_lock then infobus_publish_seq takes info_lock: opposite order (latent deadlock, no DUMP_LOG at level 1).
- params already has double-buffered cal table + atomic active flip, so CAL build can run outside the lock.
- Real hardware vs twin: no baud simulation; UART RX ISR runs long, executing commands/CRC in interrupt context. On nRF I'd move cmd handling to a high-priority thread.
Baseline run: 10/12 pass, hk-deadline fails from frame 302 (26 ms max, then persistent 10.6 ms), hk-latency p99 13.3 ms. Matches incident.

Plan: make info_lock a k_mutex, compute snapshot and CAL table outside the lock, keep lock hold to copying the 20-byte snapshot, move logbook call out of lock, drop the redundant verify/cross-check loop in CAL (3 pow per point -> 1, still exact double reference formula), read counters/param_crc in send_hk outside the lock.
Expect: latency back to ~0.36 ms baseline, CAL table identical.

## Block 1, run 2 (~min 6)
Result: CAL windows fixed (max 0.57-0.68 ms). New failure: frames 642-647 late by 7.3 -> 2.3 ms starting at the command script 6.50 s; p99 0.7 ms, max 7.3 ms. All else passes.
Diagnosis: execute_cmd runs inside the halolink UART ISR. Each ACK recomputes params_crc (512-byte bitwise CRC) and logbook_add_cmd takes log_lock from ISR. A 16-command burst at 41 us spacing keeps the ISR busy ~7 ms, preempting bus_sched (prio 2).
Fix: ISR only parses and posts the CMD to a msgq; a new uplink worker thread at prio 3 (above telemetry 8, below bus_sched 2) executes commands and sends ACK. Same CPU total, but HK preempts it.
Note for mentors: taking a k_mutex in an ISR is an API misuse in Zephyr; it happened to work uncontended here. Also the level-1 starter silently no-ops PARAM_SET (#if CONFIG_HALO_LEVEL == 1) - worth documenting.

## Block 1, run 4 (~min 12)
Build slip: K_MSGQ_DEFINE already expands with static; removed duplicate static, rebuilt.
Result: all 12 checks pass, 102/102. HK p99 0.7 ms, max 0.8 ms; 990/990 HK, 258/258 science, 164/164 CMD, TRACE ok, never 3 missed HK.
Mentor notes:
- What students will struggle with: recognising that the UART RX ISR is doing the command work; the CAL-only fix moves the failure to the 6.5 s script, which is a good teaching moment. Also k_sem vs k_mutex, and moving computation vs I/O out of critical sections.
- Realism: UART RX ISR doing a 512-byte bitwise CRC per ACK and taking a mutex is not how I'd write Zephyr; no baud timing on the twin hides framing overrun risks; the calibration verification loop that recomputes every point 3x is contrived bloat (real code would not spend 13 ms in a lock like that); logbook flush holding a mutex across a 120 ms sleep would block logbook writers on real hardware too.
- Scenario quality: incident extract matches the twin; fixed tick and Renode quantum make timing repeatable. Hints untouched.
Feeling: satisfied, confidence 5/5, realism 3/5.

BLOCK DONE

