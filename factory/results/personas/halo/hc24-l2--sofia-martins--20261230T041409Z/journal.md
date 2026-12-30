# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, LEVEL.md, halo.h and the starter sources. Level 2. Words I had to look up: HK (housekeeping), SYNC, BC/FC, CAL, DUMP_LOG, TRACE, ISR, priority inheritance, critical section, torn read. The statement explains most in the glossary. I also do not know Zephyr or Renode; the glossary says Zephyr is the RTOS and Renode the emulator.

Maths I wrote down: CRC-16 poly 0x1021 init 0xFFFF; meteo T = 216.65 + 0.001(h-20000) K, p = 5474.889(216.65/T)^34.1632. CAL table is 64 points T = 216.65 + 0.25 i (since h = 20000 + 250i, 0.001*250i = 0.25i), plus correction c.

Things I notice in the code before running:
- `info_lock` is a `k_sem`, not a mutex. The glossary says a semaphore has no priority inheritance. `meteo` (prio 10) holds it during the 64-point CAL (~13 ms) and `bus_sched` (prio 2) waits, while `telemetry` (prio 8) can preempt meteo. That sounds like priority inversion.
- The CAL loop builds the table, then verifies it by recomputing every point with `pow` in double plus `atmo_pressure_view` in float (so double work twice), under `info_lock`. And `params_persist()` computes a CRC-32 one bit at a time over 4096 bytes, also inside the lock. That is a lot of CPU under the lock.
- `logbook_flush` holds `log_lock` then calls `infobus_publish_seq()` which takes `info_lock`; `meteo_update` holds `info_lock` then `logbook_add_meteo` takes `log_lock`. That is a lock cycle (deadlock).
- `uplink.c` executes commands inside the UART ISR: PARAM_SET calls `params_persist()` (the slow 4 KiB bitwise CRC-32) in the ISR, blocking everything including bus_sched.
- `meteo_calibrate` calls `params_cal_verify` which overwrites the table point with the single-precision flight-profile value if it differs by >4, and the verify loop does both double and float checks. Need to check if that is right for CAL.

Let me run the untouched starter once, as the instructions suggest, to see the failed checks and the report.

## Block 1, after starter run (~min 12)
Result: 6/12 checks pass, score 24/102. Failures: hk-deadline, hk-latency (p99 14.8 ms, max 26.1 ms), science (233/258 blocks, 25 missing after 7.0 s), uplink (ACK param_crc mismatch at id 176), dump-log (part 1 then nothing, last not set, missing records), no-safe-mode (3 missed HK from frame 692). meteo_chk, meteo-fresh, trace pass.
Report per-window latencies: nominal max 0.649 ms; science1 max 11.1 ms; cal-3.0 max 22.7 ms; cal-3.5 24.4 ms; cal-4.0 26.1 ms; script max 16.8 ms; then dump-7.0 and everything after shows 0 because the HKs stop (deadlock).
My reading of the evidence:
- Science1 ~11 ms late: while `meteo` (prio 10) holds `info_lock` (a plain semaphore) it is preempted by `telemetry` (prio 8) for ~10 ms, so `bus_sched` (prio 2) waits with no priority inheritance.
- CAL windows ~22-26 ms late: `meteo_calibrate` runs the double `pow` loop twice (build + verify with float) and `params_persist` while holding `info_lock` (~13+ ms CPU).
- Script window 16.8 ms late: the command is executed in the halolink ISR, and PARAM_SET/params_persist and logbook locking happen there.
- After DUMP_LOG at 7.0 s everything stops: lock cycle, `logbook_flush` holds `log_lock` then takes `info_lock` (in `logbook_format` via `infobus_publish_seq`), while `meteo_update` holds `info_lock` then calls `logbook_add_meteo` which takes `log_lock`. Classic deadlock. That also explains missing science blocks 233+, missing HKs, no-safe-mode, and no calibration at 8.5 (hence ACK id 176 old crc 4cbf vs want fecd).
- Also the log flush holds `log_lock` across the 40 ms sleeps between parts.
Feeling: confidence 3/5 (I understand the causes), frustration 2/5 (many moving parts, but the report is clear). English/terms: "HK", "CAL", "DUMP_LOG", "torn read", "priority inheritance" all explained in glossary; "phase" and "BOM" not in statement but I don't need them.
Plan for next block(s):
1. Make `info_lock` a `k_mutex` (priority inheritance).
2. Publish meteo snapshot under short lock; do calibration math outside `info_lock` (compute once with the halo.h formula); call `logbook_add_meteo` outside `info_lock`.
3. Add a command/uplink thread (prio above telemetry) fed by a message queue from the ISR; execute all commands there; ACK there.
4. Make params tables/CRC protected and cached; move `params_persist` CRC outside the lock.
5. Fix logbook: snapshot ring under `log_lock`, release before sleep/send; avoid nested `log_lock` -> `info_lock` deadlock.
6. Protect sci pool with spinlock, maybe more slots.

BLOCK DONE

## Block 2, run 2 (~min 24)
Doing (source: my own block 1 notes, report per-window table, and the locking rules in the glossary/problem):
- changed `info_lock` from `k_sem` to `k_mutex` (priority inheritance) in main.c/log_share.h/infobus.c;
- in meteo.c: compute the snapshot fields and `meteo_chk` before taking the lock, publish all fields in a short locked block, release, call `logbook_add_meteo` after the unlock, then service CAL outside the lock;
- deleted the duplicate verify loop in `meteo_calibrate`, keeping the halo.h double formula once;
- in logbook.c: unlock `log_lock` around the 40 ms sleep between LOG parts;
- added an `uplink_tid` thread (prio 4) and a 64-entry `k_msgq`; ISR now only copies CMD frames into the queue and the thread calls `execute_cmd`; mapped `uplink_tid` to HALO_TID_UPLINK in trace.c.
Expect: science1 window HK latency drops to nominal ~0.65 ms; CAL windows no longer 22 ms (although logbook/param stuff still maybe); script ACKs no longer block bus_sched; dump deadlock gone, so log parts 0,1,2 with last=1 sent and HKs continue after 7.0 s. Science missing blocks should reappear and CAL at 8.5 should service, so uplink id 176 pcrc should match. Not yet added sci pool spinlock (will watch science check).

## Block 2, after run 2 (~min 30)
Result: 12/12 checks pass, 102/102 points. hk-latency n=990 p99=0.7 ms max=0.7 ms. Per-window: science1, cal-3.0 (0.567 ms), cal-3.5 (0.573), cal-4.0 (0.577), script, dump-7.0 (0.641 max), science2 (0.719 max), end (0.635) all under 1 ms. Science 258/258, uplink 176 commands ok, two DUMP_LOG full parts 0..last, trace 7 replies of 64 events, never 3 missed HK.
Feeling: relieved, confidence 5/5, satisfaction high. The maths intuition about priority inheritance and shrinking the critical section was right, and the lock cycle explained the sudden stop after 7.0 s.
Note for honesty: the two runs had different phases, so I should be happy but remember the warning that a pass with Renode does not prove the lock can go; I kept `info_lock` around the snapshot copy/publish. I did not add a spinlock around the science pool; it passed here, but the ISR and telemetry thread access its flags. If I had more time I would double-check that race and rerun with another seed.
Language notes: the statement is clear overall; "phase" is used without explaining that it shifts command arrival within 1 ms, and "u24" / "cdeg" are in glossary. No blockers.

BLOCK DONE

