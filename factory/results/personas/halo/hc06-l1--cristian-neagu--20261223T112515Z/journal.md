# Journal of Cristian Neagu

## Block 1, run 1 (~min 5)
Ran the untouched starter first. Build/boot/science/uplink/trace all pass; only hk-deadline and hk-latency fail (late HK starting frame 302 right at the 3.0 s CAL window, max 24 ms).
Doing: pattern-matched it. meteo holds info_lock (a plain semaphore, no priority inheritance) during the whole calibration and model eval, and bus_sched (prio 2) blocks on it while telemetry (prio 8) keeps preempting the low-prio holder. Switched info_lock to a mutex and moved CAL + model eval outside the lock so only the snapshot copy/publish is critical.
Expect: both HK checks green.
Result: 101/101, all 11 checks pass. HK p99 0.6 ms, max 1.1 ms. Science still 258/258, uplink 16/16 ACK ok. Done in two runs.
Feeling: confidence 5/5, frustration 1/5. Nice, quick green.
Next: nothing, session solved. Pizza time.

BLOCK DONE

