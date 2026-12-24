# Journal of Ana Georgescu

## Block 1, min 0 — first read

Read problem.md, LEVEL.md, renode/README.md, halo.h and the whole firmware tree in one pass. Level 1: CAL at 3.0/3.5/4.0 s, slow 12-command burst at 6.0 s, science pass 2 at 8.0 s. Checks: hk-deadline 2 ms, hk-latency p99 <= 1 ms / max <= 1.8 ms, all 11 must pass.

What I see in the code, first pass (before running anything):
- `info_lock` is a `k_sem` (no priority inheritance) and is held in `meteo_update` across the entire CAL rebuild (`meteo_calibrate`: 2x64 double `pow()` + 2x64 float `atmo_pressure_view`), across `params_persist()` (bitwise CRC-32 over a 4 KiB image) and across the atmosphere `powf()` for the snapshot. The header comment itself says 13 ms CPU, 22-31 ms with telemetry preemption. `bus_sched` (prio 2) blocks on that sem while `telemetry` (prio 8) preempts the prio-10 meteo holder: textbook unbounded priority inversion on a 2 ms deadline. Real Zephyr: a mutex would inherit, but holding a lock for 20+ ms is still wrong for HK — shrink the critical section to the snapshot publish.
- `meteo_update` calls `logbook_add_meteo()` while holding `info_lock`, taking `log_lock`; `logbook_format` takes `info_lock` (via `infobus_publish_seq`) while holding `log_lock`. Opposite order -> latent deadlock. Level 1 has no DUMP_LOG, but I'll fix the nesting anyway.
- `logbook_flush` holds `log_lock` for ~120 ms across `k_msleep(40)`; `logbook_add_cmd` is called from the halolink ISR and does `k_mutex_lock(K_FOREVER)` — blocking in ISR if contended. Level 1 burst is only NOP/CAL, no DUMP_LOG, so latent here too.
- `bus_sched_thread` waits on `sync_tick` (k_sem max 1) and takes one frame per wake. If the queue ever builds up (a >10 ms stall), the leftover frames are drained one per new SYNC, so HK latency stays ~10 ms (one frame behind) forever. Matches incident b1-cal: after the CAL stall lat=10364 µs sustained. Fix: drain the whole queue per wake; maybe counting sem or just loop.
- `params_crc()` (called from HK thread and ACK ISR) reads `param_table`/`cal_tables[cal_active]`; `params_cal_commit` memcpy's into the inactive table then flips. Double buffer protects a reader against a single swap, but I want commit short and protected against concurrent param CRC in ISR/thread (level 2 PARAM_SET).
- Snapshot publish is in place under the lock; keep it atomic (the whole struct copy under lock) or double-buffer, so `meteo_chk` stays consistent.
- `atmo` model looks correct against the spec; CAL formula matches halo.h (`h = 20000 + 250i`, `T = 216.65 + 0.25i`, `p = 5474.889*(216.65/T)^34.1632`, + correction). `params_cal_verify` cross-check with single-precision `pv` at t_s=(h-21000)/6: float error there should be < 1 Pa, threshold 4 Pa. Keep an eye on it at the lower altitudes (t_s negative).
- `params_persist` computes config_crc nobody reads; it still burns CPU (4096 B x 8 bit loop). Not a deadline problem once out of the lock, but worth checking cost.
- ISR `handle_frame` executes commands inline: NOP/CAL cheap; TRACE builds 513 bytes and `trace_collect` O(n^2) inside irq_lock in ISR; ACK does `params_crc()` bitwise 512 B in ISR. Level 1 TRACE is at 9.5 s; check the run.

Plan: run the untouched starter once to confirm baseline/report shape (I have 10 runs), then implement the lock/section fixes. No hints unless the twin behaves unlike real hardware.
Feeling: confidence 4/5, frustration 1/5. Clear textbook RTOS concurrency bugs; CAL math and persist inside the lock is the ugly one.
Next: run starter.

## Block 1, run 1 (~min 8) — untouched starter
Result: build/boot/hk-consistent/meteo-fresh/science/uplink/dump-log/no-safe-mode/trace PASS; hk-deadline and hk-latency FAIL exactly as described: frames 302,303 late by 22.7/13.1 ms at the 3.0 CAL, then 676 more frames permanently ~10.6 ms late, missing 990. p99 13.1 ms, max 24.7 ms. Confirms both mechanisms: the 20+ ms lock hold at CAL and the one-frame lag from draining one queued SYNC per wake.
Feeling: confidence 4/5, frustration 1/5. No surprises.

## Block 1, run 2 (~min 12) — fixes before run
Doing:
- info_lock is now a k_mutex (PI) in main.c/log_share.h, all users take/release it properly.
- meteo_update computes the snapshot and runs CAL/verify/persist outside info_lock; only the three publish calls (seq/t_ms, values, chk) are inside the mutex, still atomic for readers. logbook_add_meteo moved after unlock. Only remaining nesting is logbook_format taking log_lock then info_lock (now short, and flush no longer holds log_lock across sleep).
- params.c: added a short spinlock around param_table/cal table reads (params_crc), param_table write, cal commit memcpy+swap, and the persist copy; CRC32 over the 4 KiB config image runs outside the lock.
- bus_sched: copies snapshot under the mutex, reads counters and param_crc after unlocking; drains all queued SYNC frames per wake.
- logbook: ring guarded by a short spinlock so logbook_add_cmd is safe from the halolink ISR; flush snapshots the ring and formats/sends parts without holding any lock across k_msleep.
Expect: CAL critical section drops to microseconds, HK lat ~360 us baseline, p99/max within limits, all 11 pass.
Next: run-twin.

## Block 1, run 2 result (~min 18)
Result: 11/11, 101/101. hk-deadline frames 50-999 no HK over 2.0 ms; hk-latency n=990 p99 0.9 ms, max 1.6 ms. CAL windows max 0.567/0.573/0.578 ms. Science pass 2 max 1.591 ms (p99 0.719 ms) — that spike is the halolink RX ISR parsing the 1030-byte SCI frame byte-by-byte with a bitwise CRC, blocking the bus side; real hardware would use DMA/ring buffer and this is the tightest margin in the run. Science SCI_OUT p99/max 21.1 ms. All 16 CMDs acked once in order. meteo_chk valid 990/990. TRACE 64 paired events.

Mentor notes / realism:
- The scenario is believable and the injected faults are the ones teams actually ship: k_sem used as a mutex for a shared snapshot, and a build/commit/config-persist path done inside the critical section. The one-frame-lag bug in the SYNC queue (k_sem max 1 + take-one-per-wake) is a nice second-order trap: fixing only the CAL lock hold still leaves latency permanently at +10 ms if the queue ever backs up.
- Realism issue: the baseline HK latency is ~0.55-0.64 ms for a 27-byte frame because uart_poll_out in Renode is slow; on real STM32F4 at any sane baud it is tens of microseconds. The 2 ms deadline and 1.0 ms p99 leave almost the whole budget to emulator/polling overhead, so students get little headroom. Science 2 max 1.59 ms is close to the 1.8 ms max limit and is dominated by the 1 KB SCI RX ISR (bitwise CRC per byte in ISR). A real driver would not parse and CRC 1030 bytes inside the UART ISR with the bus deadline at 2 ms.
- Other real-hardware differences: halolink TX drains by writing DR in the ISR, halobus HK uses uart_poll_out from a thread; blocking k_mutex_lock(K_FOREVER) inside an RX ISR (starter logbook_add_cmd) is illegal/contended in Zephyr; logbook_flush held a mutex across k_msleep(40) for 120 ms. Fixed by spinlock for the ring and snapshot-then-send in flush.
- There is a `params_persist()` recomputing a bitwise CRC-32 over a 4 KiB image nobody reads; it is pure CPU burn in the meteo thread (fine once out of the lock, but it would be the first thing to drop or table-drive in production).
- Level 1 `execute_cmd` has `#if CONFIG_HALO_LEVEL == 1` ignoring PARAM_SET; compile-time level switch is a bit artificial but harmless.

What students will struggle with:
1. Seeing that the 10 ms sustained latency after 3.1 s is a separate bug from the 22 ms CAL stall (sync queue backlog drained one frame per SYNC).
2. Knowing k_sem has no priority inheritance and that a mutex alone is not enough when the section is 20+ ms; the real fix is moving CAL/verify/persist out of the lock.
3. Lock order between info_lock and log_lock (latent deadlock at level 2 DUMP_LOG), and taking a mutex in ISR context.
4. Keeping the snapshot publish atomic after shrinking the critical section, so meteo_chk stays valid in every HK.

Hints used: 0. Runs used: 2 (one baseline, one fixed). Time used: about 18 minutes of the block, well under the 180 budget. Session complete: all 11 checks pass.

BLOCK DONE