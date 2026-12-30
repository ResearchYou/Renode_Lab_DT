# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (main.c, bus_sched.c, meteo.c, infobus.c, params.c, uplink.c, logbook.c, frame.c, halo.h), then skimmed problem.md/LEVEL.md and the incident b1-cal.txt. Level 1. Looks like classic RTOS stuff: info_lock is a k_sem (no priority inheritance), held across the CAL computation and publish, and bus_sched prio 2 blocks on it while telemetry prio 8 can preempt the low-prio meteo holder. Also the CAL loop + params_persist CRC32 run under the lock, and params_crc is a bitwise 512-byte CRC in the HK/ACK path. I want a baseline run first to see the failed checks and latency table.

Doing: running the untouched starter once.
Expect: hk-deadline and hk-latency fail around CAL windows and science pass; the rest green.
Result: matches. 67/102, only hk-deadline and hk-latency fail. p99 13.3 ms, max 24.7 ms, nominal 0.649 ms. Evidence showed every HK after the CAL stays 10.6 ms late and frame 990 missing: sync_tick sem (max 1) loses wakeups while bus_sched is blocked, so the queue stays one frame behind forever. Also info_lock is a k_sem held across calibration (22-24 ms late).

## Block 1, run 2 (~min 12)
Doing: changed info_lock to a mutex (priority inheritance), moved calibration and snapshot value computation outside info_lock, kept only the publish copy under it; send_hk copies snapshot under lock and reads counters/param_crc after unlocking; bus_sched drains all queued SYNC frames per wakeup; cached param_crc in params.c recomputed on table change so HK/ACK paths don't walk 512 bytes bit-by-bit.
Expect: all 12 checks green, HK max well under 1.8 ms.
Feeling: confident 4/5, this is textbook priority inversion + lost wakeup.
Result: 12/12 checks, 102/102 points. HK p99 0.6 ms, max 0.7 ms; CAL 3.0 window max 0.511 ms, script 0.213 ms. Science, uplink, trace all still green.
Feeling: good, 5/5. Took two runs and about 15 minutes.
Next: nothing failing; done.

BLOCK DONE