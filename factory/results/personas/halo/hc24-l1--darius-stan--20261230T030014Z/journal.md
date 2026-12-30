# Journal of Darius Stan

## Block 1, run 1 (~min 8)
First run was like submit to judge: 67/102, only hk-deadline and hk-latency red, something about CAL at 3.00 s and latencies jumping to 10-20 ms. Read the incident log and meteo.c. I saw info_lock is a k_sem and meteo holds it during the whole 13 ms calibration, and telemetry (prio 8) preempts meteo (prio 10) while bus_sched (prio 2) waits. Changed info_lock to k_mutex (priority inheritance, source: problem.md glossary) and moved the calibration and snapshot math outside the lock, only locking for the publish (source: problem.md "Critical section"). Expect hk-deadline and hk-latency green.

## Block 1, run 2 (~min 25)
Result: CAL windows fixed (latencies 0.57 ms), but now command script at 6.50 s is red, late HK by up to 7.3 ms. The RX interrupt is doing all the command work (CRC, ACK, logbook) for 16 cmds back-to-back and blocking bus_sched. Moved command execution into a thread at priority 4 (above telemetry 8, below bus_sched 2) with a 32-entry queue. Expect script window green.

## Block 1, run 3 (~min 45)
Result: 102/102, all 12 green. HK p99 0.7 ms max 0.8 ms. Done. Cool sim.
Next: hand in.

BLOCK DONE

