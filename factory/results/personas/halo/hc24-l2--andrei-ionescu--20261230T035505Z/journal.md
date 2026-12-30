# Journal of Andrei Ionescu

## Block 1, baseline (~min 0)
Read the starter first, then skimmed problem.md and LEVEL.md (level 2). Ran the untouched tree once.
Result: 6/12 checks, 24/102. hk-deadline and hk-latency fail around CAL (frames 302+, 10-24 ms); after the command script the HK falls one SYNC behind (~10.6 ms) forever. At 7.0 s DUMP_LOG nothing comes back and all HKs stop -> deadlock. Science misses blocks 233+ after 8.0 s. uplink only fails at the last TRACE because the 8.5 s CAL never gets serviced.
Feeling: confidence 3/5, frustration 2/5. Classic three concurrency bugs: a non-PI semaphore held across a 13 ms calculation, command execution inside the UART ISR, and a log_lock -> info_lock / info_lock -> log_lock cycle.
Next: make info_lock a mutex, move calibration and snapshot computation out of the critical section, move CMD execution to a thread, and fix the lock nesting.

## Block 1, before run 2 (~min 10)
Doing: changed info_lock to k_mutex; meteo computes calibration and snapshot outside info_lock and only copies under it; logbook_add_meteo no longer called under info_lock (breaks the lock cycle); bus_sched drains all queued SYNCs; CMDs go through a queue to a new uplink thread at prio 4; cmd_count/param_crc and PARAM_SET update under info_lock, logbook outside it.
Expect: CAL no longer blocks HK, command script no longer delays SYNC, DUMP_LOG no longer deadlocks, all 12 checks pass or at least hk/uplink/dump move to near pass.
Feeling: confidence 4/5, annoyance 1/5 at the HAL-style comments lying about the lock.

## Block 1, after run 2 (~min 22)
Result: all 12 checks PASS, score 102/102. HK p99 0.685 ms, max 1.017 ms; CAL windows max ~0.57 ms (was 24 ms); science 258/258; 176 CMDs acked correctly; both DUMP_LOGs complete with HK continuing; 7 TRACE replies valid.
Feeling: confidence 5/5, satisfaction 5/5. The real-time faults were exactly the three textbook patterns: no priority inheritance plus a huge critical section, ISR doing the command work, and lock-order inversion. Renode itself is fine; Zephyr devicetree/Kconfig was the unfamiliar part but the starter build config was already there.
Next: done, write feedback.

BLOCK DONE

