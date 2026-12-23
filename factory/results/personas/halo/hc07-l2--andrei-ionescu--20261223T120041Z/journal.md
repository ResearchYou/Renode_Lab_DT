# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 8)
Read the firmware first (as usual), then skimmed problem.md and the three incident files. Then I opened Kconfig and it literally spells out the three bugs in the help text: priority inversion on info_lock (B1), logbook lock-order deadlock (B2), command execution in the halolink ISR (B3). Source: firmware/Kconfig help text + incident logs. OK, free spoilers. In industry you'd never put the bug list in a Kconfig comment, but fine.

What I changed before the first run (big batch, like I always do):
1. `info_lock` is a plain k_sem, so no priority inheritance. Switched it to K_MUTEX_DEFINE and updated bus_sched.c, infobus.c, meteo.c, log_share.h.
2. meteo_update held info_lock across meteo_calibrate (~5-6 ms) and the powf model, and called logbook_add_meteo (takes log_lock) while holding it -> ABBA deadlock with logbook_flush (log_lock -> infobus_publish_seq -> info_lock). Moved calibration + model computation outside info_lock, publish under the mutex only, logbook entry after unlocking.
3. logbook_flush held log_lock across the whole 40 ms/part sleep. Now formats the 512 chars into a local buffer under log_lock, releases, then sends the 3 parts (200/200/112 bytes, last flag on part 2) with the delays outside the lock. Still contiguous from part 0, well under 1 s.
4. Deferred CMD execution out of the UART ISR into a k_msgq + worker thread (prio 4): ISR only unpacks and k_msgq_put(K_NO_WAIT). PARAM_SET + params_persist + ACK are done under info_lock so HK param_crc can't show the new CRC before the ACK (that's the "keep ACK and parameter CRC ordering" trap I saw in the starter). cmd_count also updated under the mutex.

Expect: all 11 checks green, or at least hk-deadline/hk-latency/dump-log/no-safe-mode fixed. Worried a bit about meteo-fresh during the science pass since meteo is still prio 10 below telemetry prio 8. Let's see the report.

## Block 1, run 1 result (~min 12)
Result: 11/11 PASS, 101/101. HK latency p99=0.6 ms max=0.9 ms; 990/990 HK ok, 258/258 blocks, 135/135 CMDs acked in order with matching param_crc, both DUMP_LOGs complete. First try, no hints used.
Feeling: confidence 5/5, satisfaction 5/5. The Kconfig comment made it maybe too easy for a hackathon, but the concurrency stuff is exactly what I deal with in AUTOSAR code reviews. Zephyr mutex/PI behaving like a normal RTOS mutex, no big surprise once I read the docs. Would have preferred a west/CMake workflow I know, but the IDE Run button is fine.
Next: done, take the result to my team lead.
BLOCK DONE