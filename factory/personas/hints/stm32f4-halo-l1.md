# Hint ladder: stm32f4-multi/halo-priority-clinic

## Hint 1: where to start
Run the untouched starter once and read the failed checks. At level 1 `hk-deadline` and `hk-latency` fail, with late frames in the CAL windows; at level 2 `dump-log` and `no-safe-mode` fail too, starting at 7.0 s. Compare your latency report with `ide/problem/incidents/b1-cal.txt`, `b2-dump.txt` and `b3-uplink.txt`, and read `docs/SCENARIO.md` section 4 before editing any file.

## Hint 2: the CAL symptom
The HK latency report shows frames around 3.0, 3.5 and 4.0 s late by 10-25 ms, and the late frames continue through the science pass. That window is when `meteo` recalibrates while `telemetry` (prio 8) and `bus_sched` (prio 2) are also ready. Look at `firmware/src/meteo.c` where `info_lock` is taken and what happens between taking and giving it.

## Hint 3: the lock is not your only problem
`info_lock` is a `k_sem` in `firmware/src/main.c`, so it has no priority inheritance. Even if you swap it for a `k_mutex`, the frame at 3.0 s can still be late: measure how long `meteo` holds the lock across `meteo_calibrate()` and the snapshot publish. Inheritance only helps if the holder is preemptible or releases the lock quickly.

## Hint 4: why the latency can stay at one frame
After the first CAL stall, later HK frames can still arrive about 10 ms (one frame) late even when the lock is held only briefly. Look at how `sync_tick` is given and taken in `firmware/src/main.c` and `firmware/src/bus_sched.c`: it is a single-count semaphore that keeps only one wake-up, so a SYNC that arrives while `bus_sched` is delayed can be lost. Consider whether the wake-up signal should count pending SYNCs.

## Hint 5: shrink the critical section
The calibration and the model computation do not need the lock; only installing the finished calibration table and storing the snapshot do, each in a short critical section. Look at `firmware/src/infobus.c` and `firmware/src/meteo.c`: the starter updates the published snapshot in place, one field at a time; instead, compute into a local `struct meteo_snapshot`, then store it in one short critical section (or use a double buffer with a sequence counter). Do the same in `bus_sched.c` so it only copies the snapshot under the lock and packs/sends afterward. Keep the field set identical so `meteo_chk` stays valid.

## Hint 6: check the priority assignment
After the snapshot work, rerun and look at `hk-latency` p99 and max. If a CAL still makes HK late, check the thread priorities in `firmware/src/main.c`: `bus_sched` must be above `telemetry` and `meteo`, and no periodic thread may run a multi-millisecond computation at a priority above `bus_sched`. Look at which thread is running during the worst window in the trace.

## Hint 7: don't break consistency while fixing latency
An HK read during the starter's in-place, field-by-field update can catch a half-published snapshot and fail `hk-consistent`; if you compute into a local snapshot and store it once, the store is atomic on this target, but keeping the lock around it is still the contract. A cached HK that does not echo the SYNC frame fails the deadline check. Keep the short publish store atomic with respect to readers (hold `info_lock` around it) and keep the HK answering the SYNC frame number it was given. The reference checks are `hk-consistent` and `meteo-fresh`, and they must stay PASS when `hk-deadline` passes.

## Hint 8: verify all of level 1
Run the tests again and read every check line, not only the two that failed. Level 1 has no DUMP_LOG and only 12 commands, so `uplink`, `dump-log` and `no-safe-mode` should pass; if you changed priorities or yields, confirm `science` still returns all blocks within its size and latency bounds.
