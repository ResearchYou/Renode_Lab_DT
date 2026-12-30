# Journal of Cristian Neagu

## Block 1 (~min 0)
Sat down, skimmed problem.md and LEVEL.md: level 1, need hk-deadline + hk-latency green. Starter described as having concurrency faults around CAL and science pass. Skimmed main.c, bus_sched.c, meteo.c, infobus.c: info_lock is a k_sem (no priority inheritance) and meteo holds it while doing the ~13ms CAL computation. Looking at bus_sched priority 2 vs meteo 10 and telemetry 8; smells like priority inversion. Running untouched starter first to see the red checks.

Expect: hk-deadline/hk-latency red around 3-4s and science pass.
Result: 10/12, p99=13.3ms max=26.1ms, first late frame 302 at 3.11s right after CAL request. Matches the inversion story.

## Block 1, run 2 (~min 8)
Doing: made info_lock a k_mutex so priority inheritance works; moved CAL computation and snapshot checksum computation outside the lock; bus_sched only copies snapshot under lock, reads counters/crc after; raised meteo priority from 10 to 7 so telemetry doesn't starve publishing/CAL. Kept meteo_chk computed from the same snapshot fields before publish.
Expect: HK latency drops under 1.8ms except maybe brief spots; CAL ACK still accepted.
Feeling: confidence 3/5, a bit rushed at 2am.
Result: CAL windows fixed (max 0.567-0.677 ms), p99 0.7 ms, but now late frames 644-649 around command script at 6.5 s, max 7.3 ms decaying 1 ms per frame. Took hint 4: sync_tick is a single-count semaphore, loses wakeups when bus_sched is delayed.

## Block 1, run 3 (~min 16)
Doing: made sync_tick count up to BUS_SYNC_HISTORY so queued SYNCs each wake bus_sched; cached params_crc and recompute only on param/cal changes so the 16-command script burst in the link ISR doesn't spend milliseconds recomputing CRC.
Expect: script burst delay small and no lost wakeups; all HK under 1.8 ms.
Feeling: confidence 3/5.
Result: all 12 checks pass, 102/102, p99=0.6 ms max=1.2 ms. Script max dropped to 0.212 ms. Leaderboard points secured, pizza time.

Feeling: confidence 5/5, relieved, glad the loop was fast.
BLOCK DONE