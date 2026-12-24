# Journal of Sofia Martins

## Block 1, start (~min 0)
Sat down and read `problem/problem.md`, `LEVEL.md` (level 1), `halo.h`, `main.c`, and the source files.
Equations I wrote down first: altitude h = 21000 + 6t; troposphere/stratosphere layer T = 216.65 + 0.001(h-20000), p = 5474.889 (216.65/T)^34.1632. CRC is CRC-16/CCITT-FALSE, poly 0x1021, init 0xFFFF. HK deadline is 2.0 ms after SYNC, p99 <= 1.0 ms, max <= 1.8 ms.
Words I had to look up in the glossary: FC/BC, SYNC, HK, CAL, Rice coding, torn read, priority inheritance, critical section. Abbreviations not spelled out anywhere: `tlm_backlog`, `pcrc`, `mt`, `tc` in the evidence logs (I guessed tlm_backlog = telemetry backlog, pcrc = param_crc, mt = meteo_t_ms, tc = temp_cdeg).
From reading: `info_lock` is a `K_SEM` (not a mutex, so no priority inheritance). Meteo holds it for the whole `meteo_calibrate` (~13 ms CPU, and telemetry at priority 8 can preempt meteo at 10, so lock may be held ~22–31 ms). bus_sched (prio 2) takes info_lock in `send_hk`.
Before changing anything I will run the untouched starter once and read the failed checks. I expect `hk-deadline` and `hk-latency` to fail around 3.0–4.0 s.
Feeling: curiosity 4/5, confidence 2/5 (the Zephyr plumbing is new to me).
Next: run-twin to see baseline report.

## Block 1, run 2 (~min 12)
Run 1 result: build/boot pass, 9/11 checks pass. `hk-deadline` fails: frame 302 at 22.7 ms, then frames 304+ all ~10.6 ms late (676 more late, frame 990 missing HK); p99=13.1 ms, max=24.7 ms. Nominal latency before 3.0 s is ~0.55-0.65 ms. I see two separate things:
1. At the first CAL (3.0 s), `meteo_update` takes `info_lock` and then calls `meteo_calibrate` (~13 ms, more with telemetry preemption). HK has to wait on the lock. Also `info_lock` is a `k_sem`, no priority inheritance, so telemetry (prio 8) can preempt meteo (prio 10) while meteo holds the lock. Source: problem.md "Priority inheritance" glossary and main.c declarations.
2. After that delay, latency stays at one full SYNC period (~10.56 ms) forever. `sync_tick` is a semaphore with max count 1; when bus_sched falls behind, extra `k_sem_give` calls are lost, so it can pop only one queued frame per SYNC and never catches up. Source: main.c `K_SEM_DEFINE(sync_tick, 0, 1)` and `bus_sync_put`.
Changes (about 22 lines):
- `info_lock` changed to `K_MUTEX_DEFINE` and all uses updated to `k_mutex_lock`/`k_mutex_unlock` (priority inheritance).
- `sync_tick` max count changed from 1 to `BUS_SYNC_HISTORY` (8) so queued SYNC wakeups are not lost.
- In `meteo_update`, CAL is serviced before taking `info_lock`; the snapshot values/check are computed before the lock, published under a short lock, and `logbook_add_meteo` is called after unlocking so info_lock and log_lock are not nested.
Expect: no 10 ms tail after 3.0 s; CAL latencies drop to sub-millisecond. If some latency remains around science blocks, I will check preemption again.
Feeling: confidence 3/5 (math is clear, C/Zephyr changes are new).

## Block 1, run 3 (~min 22)
Run 2 result: huge improvement. 9/11 still, but now `n=990 p99=0.9 ms max=2.0 ms`, only frame 941 is late at 2.0 ms (limit 2.0). All CAL window spikes are gone, no more 10 ms tail.
Run 3, looking at the evidence around frame 941 (t=9.500 s): the TRACE command id=16 arrives at the same instant as SYNC frame 941. Its ACK arrives at t=9501971 (1.95 ms after cmd), HK 941 at t=9502026 (2.016 ms after SYNC). So the halolink ISR is busy building the 64-event TRACE frame (trace_collect + packing + CRC frame build) before the ACK, and bus_sched (prio 2) cannot run until the ISR finishes. Source: bc_evidence.log lines around t=9500.
I noticed `trace_tick` already exists in main.c and log_share.h but nothing uses it. I will defer the TRACE reply to a thread at priority 3 (below bus_sched prio 2, above telemetry 8): the ISR just gives `trace_tick` and sends the ACK; the thread calls the existing `send_trace()`. Changes: ~12 lines (new `trace_thread` in uplink.c, prototype in halo.h, K_THREAD_DEFINE in main.c, case TRACE gives sem). Note `events[64]` was a 512-byte array on the ISR stack too; moving it to a thread stack is cleaner.
Expect: frame 941 drops to ~1.3 ms (ACK-like ISR time + normal HK latency), max <= 1.8 ms, all 11 checks pass.
Feeling: confidence 4/5, this one was easy to localize from the timestamp.

## Block 1, run 3 result (~min 25)
Result: all 11 checks pass, 101/101, HK latency p99=0.9 ms max=1.1 ms. Frame 941 is no longer late; TRACE reply still valid (64 events, monotonic, paired).
Reflection: I fixed three things: (1) the sync wakeup semaphore lost counts, causing a permanent 10 ms offset after any delay; (2) CAL ran inside info_lock, making HK wait for ~13–25 ms, and the lock was a plain semaphore without priority inheritance; (3) the TRACE reply was built inside the halolink ISR at 9.5 s, delaying HK frame 941 to 2.0 ms. Note for the lab authors: `tlm_backlog`, `pcrc`, `mt`, `tc` in the evidence log are never defined in the problem statement; I inferred them. The `renode/README.md` was useful. `check` was not listed in the brief, so I did not use it.
BLOCK DONE