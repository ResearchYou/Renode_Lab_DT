# Journal of Ana Georgescu

## Block 1, baseline run (~min 4)
Read `problem.md` once, then `halo.h`, `main.c`, `bus_sched.c`, `meteo.c`, `infobus.c`, `logbook.c`, `uplink.c`, `params.c`. Level 2 (`problem/LEVEL.md`, `prj.conf`).
Ran the untouched starter to see the failure shape.
Result: `hk-deadline`/`hk-latency` fail from frame 302 (22.7 ms, then a permanent ~10.4 ms lag through frame 696); `dump-log` fails with last flag missing and the second DUMP_LOG gets no part; frames 697+ disappear (`no-safe-mode`). `uplink`/`science`/`trace` pass at baseline.
Diagnosis so far:
- CAL at 3.1 s runs `meteo_calibrate` (~13 ms CPU) with `info_lock` held; `send_hk` waits on `info_lock`. After it misses one SYNC, `sync_tick` is a 0/1 semaphore, so every later HK stays one frame behind. That explains incident b1 and the permanent 10.4 ms lag.
- At DUMP_LOG (7.0 s): `meteo_update` holds `info_lock` and calls `logbook_add_meteo` -> `log_lock`; `logbook_flush` holds `log_lock` and calls `logbook_format` -> `infobus_publish_seq` -> `info_lock`. ABBA deadlock; logbook never sends part 2, meteo never releases `info_lock`, HK stops. Matches incident b2.
- ISR executes CMDs synchronously: `PARAM_SET` does a bitwise 4 KiB CRC-32 plus 512-byte `params_crc` per ACK (incident b3 shows ~0.64 ms per command in the ISR); `logbook` holds `log_lock` across 40 ms sleeps.
Plan for one edit pass: make `info_lock` a mutex and shrink its critical sections; publish snapshot with CRC computed outside it and calibrate outside it; snapshot the log ring under `log_lock`, release, then send; defer CMD execution/ACK to a priority-3 thread (below bus_sched, using `info_lock` to order PARAM_SET vs HK); cache `param_crc`; table-drive CRC-32; put `sync_tick` max at 8; serialize non-ISR frame building.
Feeling: confidence 4/5, the three faults are textbook and they line up with the incident files.

## Block 1, before run 2 (~min 14)
Applied the edit pass above (`main.c`, `log_share.h`, `bus_sched.c`, `infobus.c`, `meteo.c`, `params.c`, `logbook.c`, `uplink.c`, `trace.c`, `halo.h`). No wire-format changes.
Expect: all four failing checks go green; HK latency back under 1 ms; DUMP_LOG returns 3 parts; CAL commits inside 250 ms; burst ACKs still in order with matching `param_crc`.
Feeling: confidence 3/5, mainly watching whether the burst ACK thread and the CAL outside the lock introduce new latency or ordering regressions.

## Block 1, after run 2 (~min 19)
Result: 11/11 checks pass, score 101/101. HK n=990 p99 0.6 ms max 0.7 ms; 990/990 valid and fresh snapshots; 258/258 science blocks; 135/135 ACKs in order with matching `param_crc`; both DUMP_LOGs complete within 1 s; no missed HK; TRACE well-formed.
Mentor notes / realism:
- The starter faults are realistic Zephyr mistakes: holding a lock across `pow()`/double math, `k_sem` used as a lock so no priority inheritance, a 0/1 `k_sem` losing SYNC events, ABBA lock order, and ISR-side work (CRC-32 over 4 KiB + mutex from ISR context).
- Things students will struggle with: noticing the persistent one-frame lag after the first missed deadline (`sync_tick` max 1), and the lock cycle that only appears when DUMP_LOG overlaps a meteo publish. Also that `param_crc` in HK must not run ahead of the ACK the BC has seen for a PARAM_SET.
- Hardware/twin realism: UART delivery has no baud timing, so 513-byte TRACE and 200-byte LOG parts cost almost nothing on the wire; real STM32F4 USART1 at a realistic baud would change the DUMP_LOG/TRACE timing budget. `k_mutex_lock` being called from the halolink ISR by the starter would not be legal in stock Zephyr (mutexes are not ISR-safe); worth calling out in the lab notes. 2 kHz tick and 100 us quantum make timing very deterministic.
- One design note on my fix: `sync_tick` max 8 is enough because the frame ring is 8 deep; a larger backlog would need draining the ring in one wake rather than one semaphore per frame.
Feeling: confidence 5/5, satisfied; no hints used.

BLOCK DONE