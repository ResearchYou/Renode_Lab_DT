# Journal of Andrei Ionescu

## Block 1, run 1 (~min 4)
Read the starter code first: main.c, bus_sched.c, meteo.c, infobus.c, params.c, uplink.c, logbook.c, telemetry.c. Some Zephyr stuff is new to me (DEVICE_DT_GET, K_THREAD_DEFINE, devicetree overlay, K_SEM_DEFINE) but the C is readable. I skimmed problem.md after that: Level 1, 11 checks, fix HK deadline/latency.

What jumps out immediately:
- `info_lock` is a plain `k_sem` and `meteo_update` holds it around `meteo_calibrate`, which does 64 double `pow` calls twice plus a float model and `params_persist` (4 KB bitwise CRC-32). That is a huge critical section in a 2 ms HK budget. Also `k_sem` has no priority inheritance, and telemetry (prio 8) can preempt meteo (prio 10) while it holds the lock, while bus_sched (prio 2) waits.
- `meteo_update` also computes the atmosphere model and calls `logbook_add_meteo` while holding `info_lock`. `logbook_add_*` takes `log_lock`, while `logbook_flush` holds `log_lock` and calls `infobus_publish_seq()` which takes `info_lock` -> opposite lock order, a deadlock waiting to happen.
- `sync_tick` is a semaphore with max count 1. If bus_sched ever falls behind, multiple SYNC frames queue in the ring but only one token exists, so after a stall it stays one frame behind forever (the next SYNC releases one token, which answers the oldest queued frame ~10 ms late).

I'll run the untouched starter once to see the baseline report before touching anything.
Result (run 1): exactly as predicted: hk-deadline fails starting frame 302, then every following frame sits at ~10.6 ms latency; hk-latency p99=13.1 ms max=24.7 ms. Other 9 checks pass. So both the CAL stall and the one-token sync_tick coalescing are real.

Feeling: confidence 4/5, annoyance 2/5 at the Zephyr boilerplate.

## Block 1, run 2 (~min 10)
Doing:
- change `info_lock` from `k_sem` to `k_mutex` (priority inheritance: bus_sched prio 2 waiting on meteo prio 10 should boost meteo above telemetry prio 8).
- move the `meteo_update` atmosphere computation and `meteo_chk` before the lock; publish all snapshot fields under a tiny critical section; call `logbook_add_meteo` after unlocking (fixes the info_lock -> log_lock vs log_lock -> info_lock order).
- run `meteo_calibrate` outside `info_lock`; `params_cal_commit` fills the inactive table and swaps `cal_active` after a memory barrier. Whole double `pow` loop and `params_persist` (~13-30 ms) no longer block HK.
- move counters and `params_crc` out of the info_lock section in `send_hk`.
- raise `sync_tick` max count from 1 to `BUS_SYNC_HISTORY` so queued SYNCs each get a token and a temporary stall cannot leave HK permanently one frame behind.
Expect: CAL frames stay under 2 ms, no 10.6 ms tail, all 11 checks green; possibly `missing HK for frames 990` gone once no backlog at end.
Result (run 2): huge improvement. 990/990 HK valid, p99=0.9 ms, all CAL/science/uplink/trace checks pass. Only one bad frame: frame 941 late by 2.0 ms, max=2.0 ms. Frame 941 is at 9.5 s, exactly the TRACE request. The halolink ISR executes TRACE synchronously: collects 64 events, builds a 525-byte frame with the bitwise CRC-16 (~4150 loop iterations), copies it to the tx ring, then builds the ACK and computes param_crc over 512 bytes bitwise. All of that in interrupt context delays the HK thread by ~1.4 ms.
Feeling: confidence 4/5, mildly annoyed that it's 2.0 vs 2.0 ms.

## Block 1, run 3 (~min 20)
Doing: replace bitwise CRC-16 with a 256-entry lookup table generated once at boot by `halo_crc16_init()` called from main before the UARTs are enabled. Same CCITT-FALSE polynomial/init/result, much less CPU in the TRACE ISR and the HK/ACK paths. Also speeds up params_crc (512 bytes) and all frame parsing.
Expect: frame 941 under 1.5 ms, max well under 1.8 ms, all 11 checks pass.
Result (run 3): 11/11 checks, 101/101 points. p99=0.3 ms, max=0.3 ms, 990/990 HK, science 258/258, uplink 16/16, trace 64 events. The TRACE spike disappeared completely (table CRC made the whole ISR path several times faster).
Feeling: confidence 5/5, satisfaction 5/5. That was cleaner than most HALO-6-style debugging at work: baseline, identify lock/inheritance/CAL/sync-coalescing, then the one TRACE ISR spike.
Next: none, level 1 is green. Nothing worth changing now; the double-buffered cal table, mutex PI and tiny info_lock critical section also look safe for level 2, though PARAM_SET/DUMP_LOG would need another look.
BLOCK DONE

