# Journal of Ana Georgescu

## Block 1, initial read (min 0-15)
Read problem.md, LEVEL.md and the whole firmware tree once. Sketched the concurrency map.
Spotted three shipped faults immediately:
1. `info_lock` is a `k_sem` (no priority inheritance) and is held across the whole
   meteo model evaluation, `meteo_calibrate()` and `logbook_add_meteo()`. Normal HK
   latency ~0.36 ms, then a CAL at 3.0 s holds it ~10+ ms while `telemetry` (prio 8)
   preempts `meteo` (prio 10) -> inversion, HK misses deadline. Also `cal_tick` is
   reset after a tick; fine.
2. `sync_tick` is a semaphore with max count 1 while `sync_frames` is an 8-entry ring.
   Once bus_sched stalls >10 ms during CAL, one sem give is saturated/lost; the queue
   stays one frame deep forever and every HK is ~10.4 ms late (matches incident
   b1-cal.txt and the 10.4 ms floor in b2/b3).
3. Lock cycle: `meteo_update` takes info_lock then logbook_add_meteo -> log_lock,
   while `logbook_flush` holds log_lock and `logbook_format` -> infobus_publish_seq ->
   info_lock. DUMP_LOG at 7.0 s deadlocks with the next meteo publish (b2-dump.txt).
4. Additionally: `halolink_isr` executes CMDs inline (params_persist CRC-32 in ISR,
   `k_mutex_lock` via logbook_add_cmd in ISR), and `halolink_send` shares one static
   tx_frame_thread buffer among all non-ISR callers. Will defer CMDs to a thread and
   serialise frame building.

## Block 1, run 1 (starter baseline, ~min 15)
Result: 48/101, 7/11 checks pass. hk-deadline fails from frame 302 (CAL at 3.0 s) by
20.6 ms then permanent 10.4 ms offset; missing HK from frame 697 (deadlock after
DUMP_LOG at 7.0 s); dump-log fails. Science/uplink/meteo/trace pass on the starter.
Feeling: confidence 4/5, frustration 1/5. Classic priority inversion + saturated
semaphore notifier + ABBA deadlock.
Next: apply the four fixes in one edit pass, then run.

## Block 1, run 2 (~min 24)
Changed: info_lock is now a k_mutex (PI) held only for the snapshot copy; meteo CAL and
model run outside the lock and logbook_add_meteo happens after unlock. sync_tick max=8
and bus_sched drains the sync ring. logbook_flush snapshots the ring under log_lock and
releases it before the 40 ms sleeps; formatting takes info_lock outside log_lock. CMDs
are queued from halolink ISR to an uplink thread (prio 5); params CRC cached under a
params mutex, cal table locked begin..end; non-ISR halolink_send serialised with a
tx_frame mutex.
Expect: all 11 checks green, p99 well under 1 ms, max under 1.8 ms; DUMP_LOG parts
contiguous and complete; no missed HK.
Feeling: confidence 4/5, satisfaction of a clean lock audit.

## Block 1, run 3 (~min 29)
Result run 2: 91/101, 10/11. HK p99 0.6 ms max 0.7 ms, all timing/dump/meteo/trace green.
Uplink fails on HK param_crc mismatch at frames 607, 608, 618: CMD ids 54-57 arrive at
6.159-6.168 s but ACKs are delayed until 6.1707 s because meteo_calibrate holds
params_lock across all 64 powf/pow/atmo evaluations (~11 ms); HKs sampled the new crc
at the next SYNC while the ACK/table update lagged. (Also confirms BC expects HK crc
to include PARAM_SETs sent before the SYNC.)
Fix: compute all 64 calibration points outside params_lock into a local array, lock
only for the tiny table update; raise uplink thread to prio 1 so every command received
before a SYNC is applied before bus_sched reads params_crc.
Expect: uplink green, all 11 pass; watch HK max stays < 1.8 ms with prio-1 preemption.
Feeling: confidence 4/5, mild annoyance at the lock-held-across-float-math pattern.

## Block 1, run 3 result (~min 30)
Result: 101/101, 11/11 checks pass. HK p99 0.6 ms, max 0.7 ms, no late or missing HK.
Uplink, dump-log, science, meteo and trace all green. Done; no hints used.

Mentor notes (what to explain / realism):
- Fault 1: info_lock was a k_sem (no priority inheritance) held across meteo model/CAL.
  Real Zephyr fix is a k_mutex plus a short critical section; holding a lock across
  powf() is a classic mistake students will make.
- Fault 2: the saturated sync_tick (max 1) means one >10 ms stall costs a permanent
  10 ms phase offset; the incident's constant 10.4 ms floor is the tell. Students will
  chase the CAL window and miss why latency never recovers.
- Fault 3: ABBA cycle between info_lock and log_lock via logbook_format() ->
  infobus_publish_seq(); meteo_update nests info_lock -> log_lock. Flush also held
  log_lock across 40 ms sleeps. Worth teaching explicit lock-order rules and
  snapshot-then-release.
- Level 2 extra: CMDs executed in the halolink ISR, including params_persist CRC-32
  and a mutex lock; and HK param_crc must reflect PARAM_SETs sent before the SYNC,
  which is easy to break when deferring to a thread.
- Realism: Renode's UART is instant-ish (no real baud timing/wire errors), and ISR
  latency is idealized; the 10 ms SYNC / 2 ms HK deadline is a plausible RT bench.
  Debugging without RTT/J-Link (only console) is less comfortable than real hardware.
  What students will struggle with most: priority inheritance, the semaphore-vs-ring
  recovery bug, and the param_crc ordering rule.

BLOCK DONE